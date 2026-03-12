# app/games/tictactoehand/tic_tac_toe_hand.py
#
# Tic Tac Toe (hand-controlled) game refactored for BeepBoop robot:
# - Runs as a QThread
# - Uses Picamera2 (RPi5 camera)
# - Emits frames to the main UI via Qt signal
# - No OpenCV windows, no mouse UI; game starts automatically.

import cv2
import numpy as np
import time

from picamera2 import Picamera2
from libcamera import Transform
from PyQt6.QtCore import QThread, pyqtSignal
from app.system.settings import RES_DIR

USE_MEDIAPIPE = True
try:
    import mediapipe as mp
except Exception:
    USE_MEDIAPIPE = False
# NEW: optional pygame for BGM
try:
    import pygame
    HAS_PYGAME = True
except Exception:
    HAS_PYGAME = False

# ---------- UI helpers ----------
def draw_translucent_circle(img, center, radius, color, alpha=0.5, thickness=-1):
    overlay = img.copy()
    cv2.circle(
        overlay, center, radius, color, thickness=thickness, lineType=cv2.LINE_AA
    )
    return cv2.addWeighted(overlay, alpha, img, 1 - alpha, 0)


def put_text_center(
    img, text, org_center, font_scale=1.0, color=(255, 255, 255), thickness=2
):
    font = cv2.FONT_HERSHEY_SIMPLEX
    ((tw, th), baseline) = cv2.getTextSize(text, font, font_scale, thickness)
    x = int(org_center[0] - tw / 2)
    y = int(org_center[1] + th / 2)
    cv2.putText(
        img, text, (x, y), font, font_scale, color, thickness, cv2.LINE_AA
    )


# ---------- Hand tracker: index finger only ----------
class IndexTracker:
    """
    Uses MediaPipe Hands to get index fingertip (landmark 8).
    """

    def __init__(self, width, height):
        self.w = width
        self.h = height
        if USE_MEDIAPIPE:
            self.mp_hands = mp.solutions.hands
            self.hands = self.mp_hands.Hands(
                static_image_mode=False,
                max_num_hands=1,
                min_detection_confidence=0.5,
                min_tracking_confidence=0.5,
            )

    def close(self):
        if USE_MEDIAPIPE and hasattr(self, "hands"):
            self.hands.close()

    def process(self, frame_bgr):
        """
        Returns:
            idx_tip (x, y) or None
        """
        idx_tip = None
        if USE_MEDIAPIPE:
            frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
            results = self.hands.process(frame_rgb)
            if results.multi_hand_landmarks:
                handLms = results.multi_hand_landmarks[0].landmark
                p_idx = handLms[8]  # index fingertip
                x_idx = int(p_idx.x * self.w)
                y_idx = int(p_idx.y * self.h)
                idx_tip = (x_idx, y_idx)
        return idx_tip


# ---------- Tic Tac Toe logic ----------
def check_winner(board):
    """board: 3x3 list; returns 'O', 'X', 'D' (draw), or None."""
    lines = []

    for i in range(3):
        lines.append(board[i])  # row
        lines.append([board[0][i], board[1][i], board[2][i]])  # col

    lines.append([board[0][0], board[1][1], board[2][2]])
    lines.append([board[0][2], board[1][1], board[2][0]])

    for line in lines:
        if line[0] != " " and line[0] == line[1] == line[2]:
            return line[0]

    if all(board[r][c] != " " for r in range(3) for c in range(3)):
        return "D"

    return None


def ai_move(board):
    """
    Computer is X. Win if possible, else block O, else center/corners/edges.
    """

    def try_mark(mark):
        for r in range(3):
            for c in range(3):
                if board[r][c] == " ":
                    board[r][c] = mark
                    if check_winner(board) == mark:
                        return (r, c)
                    board[r][c] = " "
        return None

    # 1) Try to win as X
    move = try_mark("X")
    if move:
        board[move[0]][move[1]] = "X"
        return move

    # 2) Block O
    move = try_mark("O")
    if move:
        board[move[0]][move[1]] = "X"
        return move

    # 3) Center
    if board[1][1] == " ":
        board[1][1] = "X"
        return (1, 1)

    # 4) Corners
    corners = [(0, 0), (0, 2), (2, 0), (2, 2)]
    empty_corners = [pos for pos in corners if board[pos[0]][pos[1]] == " "]
    if empty_corners:
        r, c = empty_corners[np.random.randint(len(empty_corners))]
        board[r][c] = "X"
        return (r, c)

    # 5) Any empty
    empties = [
        (r, c) for r in range(3) for c in range(3) if board[r][c] == " "
    ]
    if empties:
        r, c = empties[np.random.randint(len(empties))]
        board[r][c] = "X"
        return (r, c)

    return None


# ---------- QThread Game ----------
class TicTacToeHandGame(QThread):
    """
    Hand-controlled Tic Tac Toe running in a background thread.

    Signals:
        frameReady(np.ndarray): current game frame (BGR) for display.
        gameFinished(): emitted when the game thread ends.
        errorMessage(str): emitted if camera/game init fails.
    """

    frameReady = pyqtSignal(np.ndarray)
    gameFinished = pyqtSignal()
    errorMessage = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._is_running = True
        self.resources_loaded = False
        # NEW: BGM
        self._bgm_started = False


    def _load_resources(self) -> bool:
        try:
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

            self.tracker = IndexTracker(self.w, self.h)

            # Board geometry
            self.board_size = int(min(self.w, self.h) * 0.7)
            self.board_x = (self.w - self.board_size) // 2
            self.board_y = (self.h - self.board_size) // 2
            self.cell_size = self.board_size // 3

            # Game state
            self.board = [[" "] * 3 for _ in range(3)]
            self.current_player = "O"
            self.winner = None
            self.state = "PLAYING"
            # SHORTER help text so it fits on screen
            self.info_text = "Hold finger 2s to place O"

            # Dwell selection
            self.dwell_cell = None  # (row, col)
            self.dwell_start = None
            self.dwell_progress = 0.0
            self.dwell_required = 2.0  # seconds

            # For auto-restart after game over
            self._gameover_time = None
            self._restart_delay = 3.0  # seconds

            self.resources_loaded = True
            return True
        except Exception as e:
            self.errorMessage.emit(
                f"Failed to start Tic Tac Toe (hand) game: {e}"
            )
            return False

    # ---------- Game helpers ----------
    def reset_game(self):
        self.board = [[" "] * 3 for _ in range(3)]
        self.current_player = "O"
        self.winner = None
        self.state = "PLAYING"
        self.info_text = "Hold finger 2s to place O"
        self.dwell_cell = None
        self.dwell_start = None
        self.dwell_progress = 0.0
        self._gameover_time = None

    def cell_from_point(self, x, y):
        if not (
            self.board_x <= x < self.board_x + self.board_size
            and self.board_y <= y < self.board_y + self.board_size
        ):
            return None
        col = (x - self.board_x) // self.cell_size
        row = (y - self.board_y) // self.cell_size
        if 0 <= row < 3 and 0 <= col < 3:
            return (int(row), int(col))
        return None
    def _init_bgm(self):
        if not HAS_PYGAME:
            return
        try:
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
            pygame.mixer.music.play(-1)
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

    # ---------- Drawing ----------
    def draw_board(self, frame):
        x0, y0 = self.board_x, self.board_y
        s = self.board_size
        c = self.cell_size

        # grid lines
        cv2.line(
            frame,
            (x0 + c, y0),
            (x0 + c, y0 + s),
            (255, 255, 255),
            3,
            lineType=cv2.LINE_AA,
        )
        cv2.line(
            frame,
            (x0 + 2 * c, y0),
            (x0 + 2 * c, y0 + s),
            (255, 255, 255),
            3,
            lineType=cv2.LINE_AA,
        )
        cv2.line(
            frame,
            (x0, y0 + c),
            (x0 + s, y0 + c),
            (255, 255, 255),
            3,
            lineType=cv2.LINE_AA,
        )
        cv2.line(
            frame,
            (x0, y0 + 2 * c),
            (x0 + s, y0 + 2 * c),
            (255, 255, 255),
            3,
            lineType=cv2.LINE_AA,
        )

        # marks
        for r in range(3):
            for col in range(3):
                mark = self.board[r][col]
                cx = x0 + col * c + c // 2
                cy = y0 + r * c + c // 2
                if mark == "X":
                    size = int(c * 0.3)
                    cv2.line(
                        frame,
                        (cx - size, cy - size),
                        (cx + size, cy + size),
                        (255, 255, 255),
                        3,
                        lineType=cv2.LINE_AA,
                    )
                    cv2.line(
                        frame,
                        (cx + size, cy - size),
                        (cx - size, cy + size),
                        (255, 255, 255),
                        3,
                        lineType=cv2.LINE_AA,
                    )
                elif mark == "O":
                    radius = int(c * 0.3)
                    cv2.circle(
                        frame,
                        (cx, cy),
                        radius,
                        (255, 255, 255),
                        3,
                        lineType=cv2.LINE_AA,
                    )

        # dwell preview (partial O)
        if self.dwell_cell is not None and self.dwell_progress > 0.0:
            r, col = self.dwell_cell
            if self.board[r][col] == " ":
                cx = x0 + col * c + c // 2
                cy = y0 + r * c + c // 2
                radius = int(c * 0.32)
                angle = 360 * max(0.0, min(1.0, self.dwell_progress))
                cv2.ellipse(
                    frame,
                    (cx, cy),
                    (radius, radius),
                    0,
                    0,
                    angle,
                    (0, 255, 0),
                    6,
                    lineType=cv2.LINE_AA,
                )
                seconds = self.dwell_progress * self.dwell_required
                cv2.putText(
                    frame,
                    f"{seconds:.1f}s / {self.dwell_required:.0f}s",
                    (cx - 70, cy + radius + 25),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (0, 255, 0),
                    2,
                    cv2.LINE_AA,
                )

    # ---------- Hand input & dwell ----------
    def handle_hand_input(self, frame, now):
        idx_tip = self.tracker.process(frame)
        hover_cell = None

        # fingertip green dot
        if idx_tip is not None:
            x, y = idx_tip
            cv2.circle(
                frame, (x, y), 8, (0, 255, 0), -1, lineType=cv2.LINE_AA
            )
            hover_cell = self.cell_from_point(x, y)

        if USE_MEDIAPIPE is False:
            cv2.putText(
                frame,
                "MediaPipe not available - hand control disabled.",
                (20, self.h - 20),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 0, 255),
                2,
                cv2.LINE_AA,
            )
            return

        if (
            self.state != "PLAYING"
            or self.current_player != "O"
            or self.winner is not None
        ):
            self.dwell_cell = None
            self.dwell_start = None
            self.dwell_progress = 0.0
            return

        if hover_cell is not None:
            r, c = hover_cell
            if self.board[r][c] == " ":
                if (
                    self.dwell_cell == hover_cell
                    and self.dwell_start is not None
                ):
                    elapsed = now - self.dwell_start
                else:
                    self.dwell_cell = hover_cell
                    self.dwell_start = now
                    elapsed = 0.0

                self.dwell_progress = elapsed / self.dwell_required

                if self.dwell_progress >= 1.0:
                    self.board[r][c] = "O"
                    self.dwell_cell = None
                    self.dwell_start = None
                    self.dwell_progress = 0.0

                    w = check_winner(self.board)
                    if w is not None:
                        self.finish_game(w)
                        return

                    self.current_player = "X"
                    self.info_text = "Computer is playing X..."
                    ai_move(self.board)
                    w = check_winner(self.board)
                    if w is not None:
                        self.finish_game(w)
                    else:
                        self.current_player = "O"
                        self.info_text = "Hold finger 2s to place O"
            else:
                self.dwell_cell = None
                self.dwell_start = None
                self.dwell_progress = 0.0
        else:
            self.dwell_cell = None
            self.dwell_start = None
            self.dwell_progress = 0.0

    def finish_game(self, w):
        self.winner = w
        self.state = "GAMEOVER"
        # In GAMEOVER, we don't use info_text for result anymore (only bottom text),
        # but we can set it to something neutral if you like.
        self.info_text = ""
        self._gameover_time = time.time()

    # ---------- QThread run ----------
    def run(self):
        if not self._load_resources():
            self.gameFinished.emit()
            return
        # NEW: start BGM
        self._init_bgm()
        while self._is_running:
            try:
                frame = self.picam2.capture_array()
            except Exception:
                break

            frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
            frame = cv2.flip(frame, 1)
            now = time.time()

            # draw board first
            self.draw_board(frame)

            if self.state == "PLAYING":
                # TOP: show short instruction text while playing
                cv2.putText(
                    frame,
                    self.info_text,
                    (max(10, self.board_x), self.board_y - 20),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (255, 255, 255),
                    2,
                    cv2.LINE_AA,
                )
                self.handle_hand_input(frame, now)

            elif self.state == "GAMEOVER":
                # BOTTOM: result text only
                if self.winner == "O":
                    msg = "You WIN!"
                    color = (0, 255, 255)
                elif self.winner == "X":
                    msg = "You LOSE!"
                    color = (0, 255, 255)
                else:
                    msg = "DRAW!"
                    color = (0, 255, 255)

                put_text_center(
                    frame,
                    msg,
                    (self.w // 2, self.board_y + self.board_size + 40),
                    font_scale=1.2,
                    color=color,
                    thickness=3,
                )

                # TOP: countdown only (no result text here)
                if self._gameover_time is not None:
                    elapsed = now - self._gameover_time
                    remaining = self._restart_delay - elapsed
                    if remaining > 2:
                        countdown = "3s"
                    elif remaining > 1:
                        countdown = "2s"
                    elif remaining > 0:
                        countdown = "1s"
                    else:
                        countdown = "0s"

                    put_text_center(
                        frame,
                        f"New game in {countdown}",
                        (self.w // 2, self.board_y - 40),
                        font_scale=0.9,
                        color=(255, 255, 255),
                        thickness=2,
                    )

                # auto restart after delay
                if (
                    self._gameover_time is not None
                    and now - self._gameover_time > self._restart_delay
                ):
                    self.reset_game()

            # emit frame to UI
            self.frameReady.emit(frame)
            self.msleep(16)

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

        # NEW: stop BGM
        self._stop_bgm()
        self.gameFinished.emit()

    def stop(self):
        self._is_running = False
