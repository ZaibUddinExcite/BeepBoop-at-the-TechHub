# app/games/bubblepop/bubble_pop.py
#
# Bubble Pop game, refactored for BeepBoop robot:
# - Runs as a QThread
# - Uses Picamera2 (RPi5 camera)
# - Emits frames to the main UI via Qt signals
#
# NOTE:
# - No OpenCV windows, no keyboard/mouse UI.
# - Game starts immediately when thread starts and runs until stop() is called.

import cv2
import numpy as np
import time
import random
from app.system.settings import RES_DIR

from picamera2 import Picamera2
from libcamera import Transform
from PyQt6.QtCore import QThread, pyqtSignal

USE_MEDIAPIPE = True
try:
    import mediapipe as mp
except Exception:
    USE_MEDIAPIPE = False

# Optional audio (pygame) for pop sound
try:
    import pygame
    HAS_PYGAME = True
except Exception:
    HAS_PYGAME = False


# ---------------- UI helpers ----------------
def draw_translucent_circle(img, center, radius, color, alpha=0.5, thickness=-1):
    overlay = img.copy()
    cv2.circle(overlay, center, radius, color, thickness=thickness, lineType=cv2.LINE_AA)
    return cv2.addWeighted(overlay, alpha, img, 1 - alpha, 0)


def draw_translucent_round_rect(img, x, y, w, h, radius, color, alpha=0.5, thickness=-1):
    overlay = img.copy()
    cv2.rectangle(overlay, (x + radius, y), (x + w - radius, y + h), color, thickness=thickness)
    cv2.rectangle(overlay, (x, y + radius), (x + w, y + h - radius), color, thickness=thickness)
    cv2.circle(overlay, (x + radius, y + radius), radius, color, thickness=thickness, lineType=cv2.LINE_AA)
    cv2.circle(overlay, (x + w - radius, y + radius), radius, color, thickness=thickness, lineType=cv2.LINE_AA)
    cv2.circle(overlay, (x + radius, y + h - radius), radius, color, thickness=thickness, lineType=cv2.LINE_AA)
    cv2.circle(overlay, (x + w - radius, y + h - radius), radius, color, thickness=thickness, lineType=cv2.LINE_AA)
    return cv2.addWeighted(overlay, alpha, img, 1 - alpha, 0)


def put_text_center(img, text, org_center, font_scale=1.0, color=(255, 255, 255), thickness=2):
    font = cv2.FONT_HERSHEY_SIMPLEX
    ((tw, th), baseline) = cv2.getTextSize(text, font, font_scale, thickness)
    x = int(org_center[0] - tw / 2)
    y = int(org_center[1] + th / 2)
    cv2.putText(img, text, (x, y), font, font_scale, color, thickness, cv2.LINE_AA)


# ---------------- Synth helpers (from PC version) ----------------
def env_pop(t):
    """Short percussive envelope: fast attack + fast decay."""
    a = np.clip(t * 100, 0, 1)  # ~10 ms attack
    attack = 1 - np.cos(a * np.pi / 2)
    return attack * np.exp(-t * 35.0)


def chirp_linear(t, f0, f1):
    """Linear frequency sweep from f0 to f1 across duration."""
    dur = t[-1] if len(t) > 1 else 1.0
    return np.sin(2 * np.pi * (f0 * t + 0.5 * (f1 - f0) * (t ** 2) / dur))


def synth_pop_array_button2(sr=44100, dur_s=0.09):
    """
    Sound variant identical to testsound.py Button 2:
    0.8 * env_pop(t) * chirp_linear(t, 500, 1400)
    """
    t = np.linspace(0, dur_s, int(sr * dur_s), endpoint=False)
    wave = 0.8 * env_pop(t) * chirp_linear(t, 500, 1400)
    wave = np.int16(np.clip(wave, -1.0, 1.0) * 32767)
    return wave, sr


# ---------------- Game objects ----------------
class Bubble:
    def __init__(self, x, y, r, speed, color=(255, 255, 255)):
        self.x = x
        self.y = y
        self.r = r
        self.speed = speed
        self.color = color

    def update(self):
        self.y += self.speed

    def draw(self, frame):
        bubble_color = (255, 255, 255)
        frame[:] = draw_translucent_circle(
            frame,
            (int(self.x), int(self.y)),
            int(self.r),
            bubble_color,
            alpha=0.45,
        )
        # specular highlight
        cv2.circle(
            frame,
            (int(self.x - self.r * 0.4), int(self.y - self.r * 0.4)),
            int(self.r * 0.25),
            (255, 255, 255),
            -1,
            lineType=cv2.LINE_AA,
        )

    def is_off_screen(self, h):
        return self.y - self.r > h

    def contains(self, px, py):
        return (px - self.x) ** 2 + (py - self.y) ** 2 <= self.r ** 2


# ---------------- Hand tracker ----------------
class HandTracker:
    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.prev_gray = None
        if USE_MEDIAPIPE:
            self.mp_hands = mp.solutions.hands
            self.hands = self.mp_hands.Hands(
                static_image_mode=False,
                max_num_hands=2,
                min_detection_confidence=0.5,
                min_tracking_confidence=0.5,
            )

    def close(self):
        if USE_MEDIAPIPE and hasattr(self, "hands"):
            self.hands.close()

    def get_points(self, frame_bgr):
        if USE_MEDIAPIPE:
            frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
            results = self.hands.process(frame_rgb)
            tips = []
            if results.multi_hand_landmarks:
                for handLms in results.multi_hand_landmarks:
                    for idx in (4, 8, 12, 16, 20):
                        lm = handLms.landmark[idx]
                        x = int(lm.x * self.width)
                        y = int(lm.y * self.height)
                        tips.append((x, y))
            return tips
        else:
            # Fallback: simple motion centroids
            gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
            gray = cv2.GaussianBlur(gray, (7, 7), 0)
            if self.prev_gray is None:
                self.prev_gray = gray
                return []
            delta = cv2.absdiff(self.prev_gray, gray)
            self.prev_gray = gray
            thresh = cv2.threshold(delta, 25, 255, cv2.THRESH_BINARY)[1]
            thresh = cv2.dilate(thresh, None, iterations=2)
            contours, _ = cv2.findContours(
                thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
            )
            pts = []
            for c in contours:
                if cv2.contourArea(c) < 1500:
                    continue
                M = cv2.moments(c)
                if M["m00"] != 0:
                    cx = int(M["m10"] / M["m00"])
                    cy = int(M["m01"] / M["m00"])
                    pts.append((cx, cy))
            return pts


# ---------------- QThread Game ----------------
class BubblePopGame(QThread):
    """
    Bubble Pop game running in a background thread.

    Signals:
        frameReady(np.ndarray): current game frame (BGR) for display.
        gameFinished(): emitted when the game thread ends.
        errorMessage(str): emitted if camera or game init fails.
    """

    frameReady = pyqtSignal(np.ndarray)
    gameFinished = pyqtSignal()
    errorMessage = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._is_running = True
        self.resources_loaded = False
        self.pop_sound = None  # pygame sound object if audio is available
        # NEW: BGM flag
        self._bgm_playing = False



    def _init_audio(self):
        """
        Initialise pygame mixer once, create the synthetic pop sound,
        and start looping bgm.mp3 if it exists.
        """
        if not HAS_PYGAME:
            self.pop_sound = None
            self._bgm_playing = False
            return

        # 1) Ensure mixer is initialised (but don't keep quitting/re-initing)
        try:
            if pygame.mixer.get_init() is None:
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
        except Exception:
            # Fallback: try default init
            try:
                pygame.mixer.init()
            except Exception:
                self.pop_sound = None
                self._bgm_playing = False
                return

        # 2) Build synthetic pop sound (same as before)
        arr_mono, sr = synth_pop_array_button2(sr=44100, dur_s=0.09)
        init = pygame.mixer.get_init()  # (freq, size, channels)
        channels = init[2] if init else 1
        if channels == 1:
            arr_for_mixer = arr_mono  # shape (N,)
        else:
            # duplicate mono into stereo if needed
            arr_for_mixer = np.column_stack((arr_mono, arr_mono))  # shape (N,2)
        arr_for_mixer = np.ascontiguousarray(arr_for_mixer, dtype=np.int16)

        try:
            self.pop_sound = pygame.sndarray.make_sound(arr_for_mixer)
            # Make pop clearly audible over music
            self.pop_sound.set_volume(1.0)
        except Exception:
            self.pop_sound = None

        # 3) Start background music (if file exists)
        self._bgm_playing = False
        bgm_path = RES_DIR / "bgm.mp3"
        if bgm_path.exists():
            try:
                pygame.mixer.music.load(str(bgm_path))
                # music a bit lower so pops stand out
                pygame.mixer.music.set_volume(0.4)
                pygame.mixer.music.play(-1)  # loop forever
                self._bgm_playing = True
            except Exception:
                # if BGM fails, just keep pop working
                self._bgm_playing = False

    def _load_resources(self) -> bool:
        try:
            # Camera init (Picamera2)
            self.picam2 = Picamera2()
            config = self.picam2.create_preview_configuration(
                main={"size": (640, 480)},
                transform=Transform(vflip=True, hflip=True)
            )
            self.picam2.configure(config)
            self.picam2.start()
            time.sleep(0.5)

            frame = self.picam2.capture_array()
            self.h, self.w = frame.shape[:2]

            # Game state
            self.tracker = HandTracker(self.w, self.h)
            self.state = "PLAYING"
            self.score = 0
            self.bubbles = []
            self.spawn_interval = (0.8, 1.6)
            self.next_spawn_at = time.time() + random.uniform(*self.spawn_interval)

            # difficulty now fixed to HARD
            self.difficulties = ["Easy", "Medium", "Hard", "Nightmare"]
            self.speed_factor = {
                "Easy": 1.0,
                "Medium": 3.0,
                "Hard": 6.0,
                "Nightmare": 12.0,
            }
            # 0=Easy, 1=Medium, 2=Hard, 3=Nightmare
            self.selected_difficulty_idx = 2  # Hard

            # Audio
            self._init_audio()

            self.resources_loaded = True
            return True
        except Exception as e:
            self.errorMessage.emit(f"Failed to start Bubble Pop game: {e}")
            return False

    # ---------- core game logic ----------
    def spawn_bubble(self):
        r = random.randint(int(self.w * 0.03), int(self.w * 0.06))
        x = random.randint(r + 10, self.w - r - 10)
        y = -r - 5
        base_speed = random.uniform(self.h * 0.003, self.h * 0.006)
        diff = self.difficulties[self.selected_difficulty_idx]
        speed = base_speed * self.speed_factor[diff]
        self.bubbles.append(Bubble(x, y, r, speed))

    def draw_score(self, frame):
        put_text_center(
            frame,
            f"Score: {self.score}",
            (self.w // 2, int(self.h * 0.08)),
            font_scale=1.2,
            color=(255, 255, 255),
            thickness=3,
        )

    def _play_pop(self, count=1):
        """Play pop sound once per bubble popped (if audio available)."""
        if not self.pop_sound:
            return
        count = max(1, count)
        for _ in range(count):
            try:
                self.pop_sound.play()
            except Exception:
                break

    def update_and_collide(self, frame):
        tips = self.tracker.get_points(frame)

        # Update bubbles & check bottom
        still_bubbles = []
        for b in self.bubbles:
            b.update()
            if b.is_off_screen(self.h):
                self.score -= 1
            else:
                still_bubbles.append(b)
        self.bubbles = still_bubbles

        # Pop with fingertips
        popped_idx = set()
        for i, b in enumerate(self.bubbles):
            for (px, py) in tips:
                if b.contains(px, py):
                    popped_idx.add(i)
                    self.score += 1
                    break

        popped_count = len(popped_idx)
        if popped_count > 0:
            # Remove popped bubbles
            self.bubbles = [
                b for i, b in enumerate(self.bubbles) if i not in popped_idx
            ]
            # Play sound
            self._play_pop(popped_count)

        # Spawn new bubbles
        t = time.time()
        if t >= self.next_spawn_at:
            self.spawn_bubble()
            self.next_spawn_at = t + random.uniform(*self.spawn_interval)

        # Draw bubbles
        for b in self.bubbles:
            b.draw(frame)

        # fingertip dots
        for (px, py) in tips:
            cv2.circle(
                frame, (px, py), 6, (0, 255, 0), -1, lineType=cv2.LINE_AA
            )

    # ---------- QThread run ----------
    def run(self):
        if not self._load_resources():
            self.gameFinished.emit()
            return

        while self._is_running:
            try:
                frame = self.picam2.capture_array()
            except Exception:
                break

            # Picamera2 gives RGB; convert to BGR for OpenCV
            frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
            frame = cv2.flip(frame, 1)

            if self.state == "PLAYING":
                self.update_and_collide(frame)
                self.draw_score(frame)

            # emit frame to UI
            self.frameReady.emit(frame)
            self.msleep(16)  # ~60 FPS max

        # cleanup
        try:
            if hasattr(self, "picam2"):
                self.picam2.stop()
                self.picam2.close()
        except Exception:
            pass

        try:
            if hasattr(self, "tracker"):
                self.tracker.close()
        except Exception:
            pass

        # Stop background music when the game thread ends
        if HAS_PYGAME and self._bgm_playing:
            try:
                pygame.mixer.music.stop()
            except Exception:
                pass
            self._bgm_playing = False

        self.gameFinished.emit()

    def stop(self):
        self._is_running = False
        # Make sure music stops even if run() hasn’t reached cleanup yet
        if HAS_PYGAME and self._bgm_playing:
            try:
                pygame.mixer.music.stop()
            except Exception:
                pass
            self._bgm_playing = False

