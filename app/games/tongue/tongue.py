# app/games/tongue/tongue.py -- REFACTORED FOR UI INTEGRATION

import cv2
import mediapipe as mp
import numpy as np
import os
import time
from picamera2 import Picamera2
from libcamera import Transform
from PyQt6.QtCore import QThread, pyqtSignal
from app.system.settings import RES_DIR

# NEW: optional pygame for BGM
try:
    import pygame
    HAS_PYGAME = True
except Exception:
    HAS_PYGAME = False

# --- CONFIGURATION ---
WINDOW_WIDTH = 480  # Smaller size for integration
WINDOW_HEIGHT = 360
TONGUE_OUT_THRESHOLD = 0.03

class TongueGame(QThread):
    """
    A QThread that runs the tongue detection game logic and emits frames for display.
    """
    cameraFrameReady = pyqtSignal(np.ndarray)
    memeFrameReady = pyqtSignal(np.ndarray)
    gameFinished = pyqtSignal()
    errorMessage = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._is_running = True
        self.resources_loaded = False
        # NEW: track BGM state
        self._bgm_started = False


    def _load_resources(self):
        try:
            apple_path = RES_DIR / 'apple.png'
            appletongue_path = RES_DIR / 'appletongue.png'

            self.apple_img = cv2.imread(str(apple_path))
            self.appletongue_img = cv2.imread(str(appletongue_path))

            if self.apple_img is None or self.appletongue_img is None:
                self.errorMessage.emit("Could not load meme images for Tongue Game.")
                return False

            self.apple_img = cv2.resize(self.apple_img, (WINDOW_WIDTH, WINDOW_HEIGHT))
            self.appletongue_img = cv2.resize(self.appletongue_img, (WINDOW_WIDTH, WINDOW_HEIGHT))
            
            mp_face_mesh = mp.solutions.face_mesh
            self.face_mesh = mp_face_mesh.FaceMesh(min_detection_confidence=0.5, min_tracking_confidence=0.5, max_num_faces=1)
            
            self.picam2 = Picamera2()
            config = self.picam2.create_preview_configuration(
                main={"size": (640, 480)},
                transform=Transform(vflip=True, hflip=True)
            )
            self.picam2.configure(config)
            self.picam2.start()
            
            self.resources_loaded = True
            return True
        except Exception as e:
            self.errorMessage.emit(f"Failed to start camera for game: {e}")
            return False

    def is_tongue_out(self, face_landmarks):
        upper_lip = face_landmarks.landmark[13]
        lower_lip = face_landmarks.landmark[14]
        mouth_opening = abs(upper_lip.y - lower_lip.y)
        return mouth_opening > TONGUE_OUT_THRESHOLD

    def run(self):
        if not self._load_resources():
            self.gameFinished.emit()
            return

        # NEW: start BGM when game starts
        self._init_bgm()
        while self._is_running:
            frame = self.picam2.capture_array()
            frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

            frame = cv2.flip(frame, 1)
            frame = cv2.resize(frame, (WINDOW_WIDTH, WINDOW_HEIGHT))
            
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR) # For mediapipe
            bgr_frame_for_display = cv2.cvtColor(rgb_frame, cv2.COLOR_RGB2BGR) # For Qt display

            results = self.face_mesh.process(rgb_frame)
            
            meme_to_show = self.apple_img
            if results.multi_face_landmarks:
                if self.is_tongue_out(results.multi_face_landmarks[0]):
                    meme_to_show = self.appletongue_img
            
            self.cameraFrameReady.emit(bgr_frame_for_display)
            self.memeFrameReady.emit(meme_to_show)
            self.msleep(30)
        
        if self.picam2: self.picam2.stop(); self.picam2.close()
        if self.face_mesh: self.face_mesh.close()

        # NEW: stop BGM when game exits
        self._stop_bgm()
        self.gameFinished.emit()

    def stop(self):
        self._is_running = False

    def _init_bgm(self):
        if not HAS_PYGAME:
            return
        try:
            # Safe re-init of mixer
            try:
                pygame.mixer.quit()
            except Exception:
                pass
            pygame.mixer.init()
        except Exception:
            return

        bgm_path = RES_DIR / "bgm.mp3"
        if not bgm_path.exists():
            return

        try:
            pygame.mixer.music.load(str(bgm_path))
            pygame.mixer.music.set_volume(0.4)
            pygame.mixer.music.play(-1)  # loop forever
            self._bgm_started = True
        except Exception:
            self._bgm_started = False

    def _stop_bgm(self):
        if not HAS_PYGAME or not self._bgm_started:
            return
        try:
            pygame.mixer.music.stop()
        except Exception:
            pass
        self._bgm_started = False
