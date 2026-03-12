#!/usr/bin/env python3
"""
Lightweight camera presence and gesture detection for iSolutions Q&A Robot.
Optimized for Raspberry Pi 5 with minimal CPU overhead.
Project: GDP 2 - LLM-driven Interactive Robot for Q&A at iSolutions
"""

import cv2  # OpenCV for camera capture and image processing
import mediapipe as mp  # MediaPipe for hand detection
import numpy as np  # Numerical operations
import time  # Timing and delays
import threading  # Background processing
from enum import Enum  # Type-safe state enumeration
from typing import Optional, Tuple, Callable  # Type hints
from collections import deque  # Efficient FPS calculation buffer

from PyQt6.QtCore import QObject, pyqtSignal, QThread # Allows the camera to display (preview) frames of what it sees
from picamera2 import Picamera2 #Needed as a library to access/use the camera  
from libcamera import Transform

# Conditional import for requests (only needed for API communication)
try:
    import requests
    HAS_REQUESTS = True
except ImportError:
    HAS_REQUESTS = False
    print("[Camera] Warning: requests library not installed - API notifications disabled")

# Robot state enumeration matching the main software API specification
class RobotState(Enum):
    """Robot states as defined in Software Plan v1.0."""
    IDLE = "IDLE"  # Waiting for user
    LISTENING = "LISTENING"  # Taking user input
    THINKING = "THINKING"  # LLM processing
    SPEAKING = "SPEAKING"  # TTS output
    ERROR = "ERROR"  # Error condition

class PresenceDetector(QObject):
    """
    Efficient presence and gesture detection for Q&A robot.
    
    Design rationale:
    - Uses Haar Cascades instead of MediaPipe FaceMesh for 10x faster face detection
    - Uses MediaPipe Hands (not Pose) for lighter gesture detection
    - Frame skipping reduces CPU usage while maintaining responsiveness
    - Background threading prevents blocking main ASR/LLM/TTS pipeline
    - Callback-based architecture for clean integration with hardware API
    """
    
    newFrame = pyqtSignal(np.ndarray)

    def __init__(
        self,
        camera_index: int = 0,
        process_every_n_frames: int = 3,
        detection_width: int = 320,
        detection_height: int = 240,
        api_base_url: str = "http://localhost:5000",
        enable_gesture_detection: bool = True,
        presence_timeout: float = 5.0,
        show_preview: bool = False
    ):
        """
        Initialize the presence detector with performance-optimized settings.
        
        Args:
            camera_index: Camera device index (0 for Pi Camera, 1 for USB webcam)
            process_every_n_frames: Process every Nth frame (higher = lower CPU, less responsive)
                                   3 = ~10 FPS on 30 FPS camera, good balance for our use case
            detection_width: Width to resize frames for processing (smaller = faster)
            detection_height: Height to resize frames for processing (smaller = faster)
            api_base_url: Base URL for robot's main API (defined in Software Plan)
            enable_gesture_detection: Enable wave detection (adds ~10% CPU overhead)
            presence_timeout: Seconds without face detection before marking person as absent
            show_preview: Show live camera preview window (useful for testing/debugging)
        """
        super().__init__()

        # Store configuration parameters
        self.camera_index = camera_index
        self.process_every_n = process_every_n_frames
        self.detection_size = (detection_width, detection_height)
        self.api_base_url = api_base_url
        self.enable_gestures = enable_gesture_detection
        self.presence_timeout = presence_timeout
        self.show_preview = show_preview
        
        # Detection state variables
        self.is_person_present = False  # Current presence status
        self.last_face_time = 0  # Timestamp of last face detection (for timeout)
        self.wave_detected = False  # Flag for wave gesture detection
        self.face_position = None  # Bounding box (x, y, w, h) of detected face
        self.frame_count = 0  # Total frames captured (for frame skipping logic)
        
        # Thread control
        self.running = False  # Flag to control detection loop
        self.thread = None  # Background thread handle
        self.lock = threading.Lock()  # Thread-safe access to shared state
        
        # Callback functions (set by main application)
        self.on_presence_change: Optional[Callable[[bool], None]] = None  # Called when presence changes
        self.on_wave_detected: Optional[Callable[[], None]] = None  # Called when wave detected
        
        # Initialize detection models
        self._init_detectors()
        
        # Performance tracking for monitoring and optimization
        self.fps_buffer = deque(maxlen=30)  # Rolling buffer of timestamps for FPS calculation
        self.last_fps_time = time.time()  # Starting timestamp for FPS measurement
    
    def _init_detectors(self):
        """
        Initialize face and hand detection models.
        
        Design choice: Haar Cascade for faces (fast, low CPU) and MediaPipe Hands for gestures.
        Avoids heavier models like MediaPipe FaceMesh (468 landmarks) or Pose (33 landmarks).
        """
        # Load Haar Cascade classifier for face detection
        # This is pre-trained model included with OpenCV, very efficient for Pi 5
        cascade_path = cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
        self.face_cascade = cv2.CascadeClassifier(cascade_path)
        
        # Verify cascade loaded successfully
        if self.face_cascade.empty():
            raise RuntimeError("Failed to load Haar Cascade face detector - check OpenCV installation")
        
        # Initialize MediaPipe Hands for wave detection (optional)
        if self.enable_gestures:
            self.mp_hands = mp.solutions.hands
            # Configure for single-hand detection to minimize CPU usage
            self.hands = self.mp_hands.Hands(
                static_image_mode=False,  # Video stream mode (faster tracking)
                max_num_hands=1,  # Only detect one hand (sufficient for wave gesture)
                min_detection_confidence=0.5,  # Balance between false positives and missed detections
                min_tracking_confidence=0.5  # Tracking confidence threshold
            )
        
        print("[Camera] Detection models initialized successfully")
    
    def start(self) -> bool:
        """
        Start camera capture and detection in background thread using picamera2.
        """
        if self.running:
            print("[Camera] ERROR: Detection already running")
            return False
        
        try:
            # Initialize and start the picamera2 instance
            self.picam2 = Picamera2()
            config = self.picam2.create_preview_configuration(main={"size": (640, 480)},
                                                              transform=Transform(vflip=True, hflip=True))
            self.picam2.configure(config)
            self.picam2.start()
            
            time.sleep(1.0)  # Allow sensor to warm up
            
        except Exception as e:
            print(f"[Camera] FATAL ERROR: Cannot open camera with picamera2: {e}")
            return False
        
        self.running = True
        self.thread = threading.Thread(target=self._detection_loop, daemon=True)
        self.thread.start()
        
        print("[Camera] Detection started with picamera2 - running in background thread")
        return True
    
    
    def stop(self):
        """
        Stop camera detection and release resources.
        """
        if not self.running:
            return
        
        self.running = False
        
        if self.thread:
            self.thread.join(timeout=2.0)
        
        # Correctly stop and close the picamera2 instance
        if hasattr(self, 'picam2'):
            self.picam2.stop()
            self.picam2.close()
        
        if self.enable_gestures and hasattr(self, 'hands'):
            self.hands.close()
        
        print("[Camera] Detection stopped and resources released")
    
    def _detection_loop(self):
        """
        Main detection loop running in background thread.
        Handles frame capture, face detection, gesture detection, and state updates.
        """
        while self.running:
            # Capture frame from picamera2 and convert color space for OpenCV
            frame = self.picam2.capture_array()
            frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
            
            # Increment frame counter
            self.frame_count += 1
            
            # Frame skipping for performance: only process every Nth frame
            # Example: if process_every_n=3, process frames 0, 3, 6, 9, etc.
            if self.frame_count % self.process_every_n != 0:
                continue  # Skip this frame
            
            # Resize frame to smaller resolution for faster processing
            # Full resolution only needed for display, not detection
            small_frame = cv2.resize(frame, self.detection_size)
            
            # Convert to grayscale (Haar Cascades work on grayscale images)
            gray = cv2.cvtColor(small_frame, cv2.COLOR_BGR2GRAY)
            
            # Detect faces using Haar Cascade
            # Returns list of rectangles (x, y, width, height) for each detected face
            faces = self.face_cascade.detectMultiScale(
                gray,  # Grayscale image
                scaleFactor=1.1,  # Image pyramid scale factor (smaller = more accurate but slower)
                minNeighbors=5,  # Minimum neighbors for detection (higher = fewer false positives)
                minSize=(30, 30)  # Minimum face size in pixels (filters out distant/small detections)
            )
            
            # Get current timestamp for timeout logic
            current_time = time.time()
            
            # Update presence state based on face detections
            if len(faces) > 0:
                # Face(s) detected - update last seen timestamp
                self.last_face_time = current_time
                
                # Find largest face (assumes closest person is most relevant)
                # Uses area (width * height) as comparison metric
                largest_face = max(faces, key=lambda f: f[2] * f[3])
                
                # Thread-safe state update
                with self.lock:
                    self.face_position = largest_face
                    
                    # Check if this is a new presence (transition from absent to present)
                    if not self.is_person_present:
                        self.is_person_present = True
                        print("[Camera] Person detected - triggering presence callback")
                        
                        # Notify main application via callback
                        if self.on_presence_change:
                            self.on_presence_change(True)
            
            else:
                # No faces detected - check if timeout exceeded
                time_since_last_face = current_time - self.last_face_time
                
                # If person was present and timeout exceeded, mark as absent
                if self.is_person_present and time_since_last_face > self.presence_timeout:
                    with self.lock:
                        self.is_person_present = False
                        self.face_position = None
                    
                    print(f"[Camera] Person left (no face for {self.presence_timeout}s) - triggering callback")
                    
                    # Notify main application via callback
                    if self.on_presence_change:
                        self.on_presence_change(False)
            
            # Gesture detection (only if person present and gestures enabled)
            # Skipping gesture detection when no one present saves CPU
            if self.enable_gestures and self.is_person_present:
                self._detect_wave(frame)
            
            # Optional: Show preview window for testing/debugging
            if self.show_preview:
                # Create display frame with visual indicators
                display_frame = frame.copy()
                
                # Draw face detection rectangle if face present
                if self.face_position is not None:
                    x, y, w, h = self.face_position
                    # Scale coordinates back to full frame size
                    scale_x = frame.shape[1] / self.detection_size[0]
                    scale_y = frame.shape[0] / self.detection_size[1]
                    x_scaled = int(x * scale_x)
                    y_scaled = int(y * scale_y)
                    w_scaled = int(w * scale_x)
                    h_scaled = int(h * scale_y)
                    
                    cv2.rectangle(display_frame, (x_scaled, y_scaled), 
                                (x_scaled + w_scaled, y_scaled + h_scaled), 
                                (0, 255, 0), 2)
                    cv2.putText(display_frame, 'Face Detected', 
                              (x_scaled, y_scaled - 10),
                              cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                
                # Show wave detection status
                if self.wave_detected:
                    cv2.putText(display_frame, 'Wave Detected!', (30, 50),
                              cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 255), 3)
                
                # Emit the frame to the main UI thread
                self.newFrame.emit(display_frame)
            
            # Update FPS calculation buffer
            self.fps_buffer.append(current_time)
            
            # Brief sleep to prevent busy-waiting and allow other threads to run
            time.sleep(0.01)
        
        # Clean up display window if preview was enabled
        if self.show_preview:
            cv2.destroyAllWindows()
    
    def _detect_wave(self, frame):
        """
        Detect hand wave gesture using MediaPipe Hands.
        
        Wave criteria: Hand raised above center of frame with fingers extended upward.
        
        Args:
            frame: Full-resolution BGR frame from camera
        """
        # Convert BGR to RGB (MediaPipe requires RGB input)
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        
        # Process frame with MediaPipe Hands
        results = self.hands.process(rgb_frame)
        
        # Check if hand(s) detected
        if results.multi_hand_landmarks:
            # Iterate through detected hands (usually just one due to max_num_hands=1)
            for hand_landmarks in results.multi_hand_landmarks:
                # Get key landmarks for wave detection
                # Landmark coordinates are normalized (0.0 to 1.0) relative to image dimensions
                # Using numeric indices: 0 = WRIST, 12 = MIDDLE_FINGER_TIP
                wrist = hand_landmarks.landmark[0]  # Wrist position
                middle_finger_tip = hand_landmarks.landmark[12]  # Middle fingertip
                
                # Wave detection logic:
                # 1. Wrist is in upper half of frame (y < 0.5, note: y=0 is top of image)
                # 2. Fingertips are above wrist (fingers extended upward)
                if wrist.y < 0.5 and middle_finger_tip.y < wrist.y:
                    # Only trigger once per wave (prevent repeated detections)
                    if not self.wave_detected:
                        # Thread-safe flag update
                        with self.lock:
                            self.wave_detected = True
                        
                        print("[Camera] Wave gesture detected - triggering callback")
                        
                        # Notify main application
                        if self.on_wave_detected:
                            self.on_wave_detected()
                        
                        # Reset flag after 2 seconds to allow re-detection
                        # Uses timer to avoid blocking detection loop
                        threading.Timer(2.0, self._reset_wave).start()
    
    def _reset_wave(self):
        """
        Reset wave detection flag (called by timer after wave detected).
        Allows wave gesture to be detected again.
        """
        with self.lock:
            self.wave_detected = False
    
    def get_presence_status(self) -> dict:
        """
        Get current detection status (thread-safe).
        
        Returns:
            dict: {
                'is_present': bool - Is person currently present
                'face_position': tuple or None - (x, y, w, h) of detected face
                'wave_detected': bool - Was wave gesture recently detected
                'fps': float - Current processing frame rate
            }
        """
        with self.lock:
            # Calculate FPS from timestamp buffer
            # FPS = number of samples / time span
            if len(self.fps_buffer) > 1:
                time_span = self.fps_buffer[-1] - self.fps_buffer[0]  # Time from oldest to newest sample
                fps = len(self.fps_buffer) / time_span if time_span > 0 else 0
            else:
                fps = 0
            
            # Return current state
            return {
                'is_present': self.is_person_present,
                'face_position': self.face_position,
                'wave_detected': self.wave_detected,
                'fps': round(fps, 1)
            }
    
    def notify_robot_state(self, state: RobotState):
        """
        Send camera status to main robot API.
        Called by main application to sync camera state with robot state.
        
        Args:
            state: Current robot state (IDLE, LISTENING, etc.)
        
        Returns:
            bool: True if notification successful, False otherwise
        """
        # Check if requests library is available
        if not HAS_REQUESTS:
            print("[Camera] Cannot notify API - requests library not installed")
            return False
        
        try:
            # Get current detection status
            status = self.get_presence_status()
            
            # POST to robot API (as defined in Software Plan)
            response = requests.post(
                f"{self.api_base_url}/camera/status",
                json={
                    'presence': status,
                    'robot_state': state.value
                },
                timeout=0.5  # Short timeout to avoid blocking
            )
            
            return response.ok
        
        except Exception as e:
            # Log error but don't crash (API might be unavailable during development)
            print(f"[Camera] API notification failed: {e}")
            return False


