from app.system.sm import Expression
from app.ui.face_view import FaceView
from app.ui.chat import ChatArea, AudioVisualizer
from app.ui.overlay import SidebarOverlay, StatusBarThin
from app.ui.history_dialog import HistoryDialog
from app.ui.application_window import ApplicationsOverlay
from app.games.Sing.jinglebell import JingleBellSinger

from app.system.settings import RES_DIR, HOME_TESTING, APP_TITLE, INACTIVITY_MS, INTRO_TEXT
import app.system.settings as settings

from PyQt6 import QtCore, QtGui, QtWidgets

import numpy as np

import sys
import os
import logging
import cv2  # for playing isolution.mp4 video
import subprocess  # for external video player (with sound)

try:
    import pygame
    HAS_PYGAME = True
except Exception:
    HAS_PYGAME = False

if not HOME_TESTING:
    from app.io.motion.motor import MotorController
    from app.io.motion.servo import ServoController
    from app.io.motion.movement import Movement


class MainWindow(QtWidgets.QMainWindow):
    closing = QtCore.pyqtSignal()

    def __init__(self):
        super().__init__()

        self.setWindowTitle(APP_TITLE)
        self.setStyleSheet("QMainWindow { background: #000; }")
        self.setMinimumSize(960, 540)
        self._initial_state_set = False
        self._immersive_mode = False  # track immersive mode
        self._game_mode_active = False  # track if a game is running full-screen
        self._history_mode_active = False  # track if history view is active
        self._history_mode_active = False  # track if history view is active
        self._apps_mode_active = False     # track if apps overlay is active
        # --- VIDEO PLAYBACK STATE ---
        self._video_mode_active = False
        self._video_capture = None
        self.video_label = None
        self.video_timer = None
        self._was_fullscreen_before_video = False 
        # --- END VIDEO STATE ---
        # --- GLOBAL BGM STATE (for System window) ---
        self._bgm_playing = False
        self._system_dialog = None
        self._system_bgm_button = None
        # --- END BGM STATE ---
        # --- JINGLE BELL SINGER STATE ---
        self._jingle_thread = None
        self._pre_sing_expression = None
        # --- END JINGLE STATE ---

        self.logger = logging.getLogger("MainWindow")

        # --- UI scaling (for fullscreen zoom) ---
        self._base_ui_width = 1280
        self._base_ui_height = 720
        self._ui_scale_min = 1.0   # don't shrink on small windows
        self._ui_scale_max = 1.8   # avoid comically huge UI
        self._ui_scale = 1.0


        # These functions must be assigned from the controller.
        self.onMicStart = None
        self.onMicConfirm = None

        self.motor_controller = None
        self.servo_controller = None
        self.movement = None
            
        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        rootV = QtWidgets.QVBoxLayout(central)
        rootV.setContentsMargins(0, 0, 0, 0)
        rootV.setSpacing(0)

        self.statusBarThin = StatusBarThin()
        rootV.addWidget(self.statusBarThin, 0)

        self.content = QtWidgets.QWidget()
        contentLayout = QtWidgets.QVBoxLayout(self.content)
        contentLayout.setContentsMargins(0, 0, 0, 0)
        contentLayout.setSpacing(0)
        rootV.addWidget(self.content, 1)
        # Keep a reference so we can re-parent ChatArea later
        self.contentLayout = contentLayout

        self.face = FaceView()
        contentLayout.addWidget(self.face, 100)

        # --- Added to display camera frames to the screen ---
        self.camera_preview = QtWidgets.QLabel(self)
        self.camera_preview.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        contentLayout.addWidget(self.camera_preview, 100)
        self.camera_preview.hide()
        # --- End of camera display ---

        self.chat = ChatArea()
        contentLayout.addWidget(self.chat, 0)

        self.sidebar = SidebarOverlay(self)
        self.sidebar.hide()

        # --- application DISPLAY WIDGETS ---
        self.application_container = QtWidgets.QWidget(self.content)
        application_layout = QtWidgets.QHBoxLayout(self.application_container)

        self.application_camera_view = QtWidgets.QLabel(self.application_container)
        self.application_camera_view.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding,
            QtWidgets.QSizePolicy.Policy.Expanding
        )
        self.application_camera_view.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        self.application_meme_view = QtWidgets.QLabel(self.application_container)
        self.application_meme_view.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding,
            QtWidgets.QSizePolicy.Policy.Expanding
        )
        self.application_meme_view.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

        application_layout.addWidget(self.application_camera_view)
        application_layout.addWidget(self.application_meme_view)
        contentLayout.addWidget(self.application_container)
        self.application_container.hide()
        # --- END application DISPLAY WIDGETS ---

        # --- Embedded conversation history panel (full-page overlay) ---
        # Parent to the main content area so it can cover the face/camera/chat.
        # We will position it manually in _layout_overlays instead of putting
        # it in the layout.
        self.history_panel = HistoryDialog([], self.content)
        self.history_panel.hide()
        # Clicking "Clear Memory" should reuse existing clear pipeline
        self.history_panel.clearMemoryRequested.connect(self._handle_history_clear)
        # Back (✕) returns to normal main UI
        self.history_panel.backRequested.connect(self.hide_history_panel)
        # --- END history panel ---
        # --- Embedded applications selection overlay (full-page) ---
        self.apps_panel = ApplicationsOverlay(self.content)
        self.apps_panel.hide()
        # Close (X) hides the overlay
        self.apps_panel.closeRequested.connect(self.hide_applications_overlay)
        # Also hide the overlay after a selection (MainWindow will still
        # forward the selection to the Controller).
        self.apps_panel.applicationSelected.connect(
            lambda _: self.hide_applications_overlay()
        )
        # --- END applications overlay ---



        self.active_application_thread = None

        self.scrim = QtWidgets.QWidget(self)
        self.scrim.setStyleSheet("background: rgba(0,0,0,0.35);")
        self.scrim.hide()
        self.scrim.mousePressEvent = lambda e: self.toggleSidebar(force_close=True)

        # --- NEW FLOATING SIDEBAR BUTTON FOR IMMERSIVE MODE ---
        self.immersive_sidebar_button = QtWidgets.QPushButton("≡", self)
        self.immersive_sidebar_button.setObjectName("ImmersiveSidebarButton")
        self.immersive_sidebar_button.setToolTip("Open menu")
        self.immersive_sidebar_button.setStyleSheet("""
            QPushButton#ImmersiveSidebarButton {
                font-size: 24px;
                color: white;
                background-color: rgba(40, 40, 40, 0.85);
                border: 2px solid rgba(100, 100, 100, 0.9);
                border-radius: 36px;
                padding: 10px;
            }
            QPushButton#ImmersiveSidebarButton:hover {
                background-color: rgba(60, 60, 60, 0.95);
            }
            QPushButton#ImmersiveSidebarButton:pressed {
                background-color: rgba(20, 20, 20, 1.0);
            }
        """)
        # 50% larger: 48 -> 72
        self.immersive_sidebar_button.setFixedSize(72, 72)
        self.immersive_sidebar_button.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor))
        self.immersive_sidebar_button.hide()
        self.immersive_sidebar_button.clicked.connect(self.toggleSidebar)
        # --- END FLOATING SIDEBAR BUTTON ---


        # --- SOUND DIRECTION LABEL (top-right of system bar) ---
        self.sound_direction_label = QtWidgets.QLabel("Sound: --°", self.statusBarThin)
        self.sound_direction_label.setObjectName("SoundDirectionLabel")
        self.sound_direction_label.setStyleSheet(
            "color: #cccccc; padding-right: 12px; font-size: 13px;"
        )
        self.sound_direction_label.setAlignment(
            QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter
        )

        bar_layout = self.statusBarThin.layout()
        if bar_layout is not None:
            # Add to the existing layout, aligned to the right edge
            bar_layout.addWidget(
                self.sound_direction_label,
                0,
                QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter,
            )
        else:
            # Fallback: manual position if for some reason there's no layout
            self.sound_direction_label.move(self.statusBarThin.width() - 120, 0)

        self.sound_direction_label.show()
        # --- END SOUND DIRECTION LABEL ---
        # --- MEMORY STATUS LABEL (short message when memory cleared) ---
        self.memory_status_label = QtWidgets.QLabel("", self.statusBarThin)
        self.memory_status_label.setObjectName("MemoryStatusLabel")
        self.memory_status_label.setStyleSheet(
            "color: #88ff88; padding-right: 12px; font-size: 12px;"
        )
        self.memory_status_label.setAlignment(
            QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter
        )

        bar_layout = self.statusBarThin.layout()
        if bar_layout is not None:
            bar_layout.addWidget(
                self.memory_status_label,
                0,
                QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter,
            )
        else:
            # Place it near the right edge if there's no layout
            self.memory_status_label.move(self.statusBarThin.width() - 120, 15)

        # Hidden by default; only shown when we need to display a message
        self.memory_status_label.hide()
        # --- END MEMORY STATUS LABEL ---

        # --- GAME CLOSE BUTTON (same size/shape/position as immersive sidebar button) ---
        self.game_close_button = QtWidgets.QPushButton("✕", self)
        self.game_close_button.setObjectName("GameCloseButton")
        self.game_close_button.setToolTip("Exit game")
        # Use the same style as immersive sidebar button for circular look
        self.game_close_button.setStyleSheet("""
            QPushButton#GameCloseButton {
                font-size: 24px;
                color: white;
                background-color: rgba(40, 40, 40, 0.85);
                border: 2px solid rgba(100, 100, 100, 0.9);
                border-radius: 36px;
                padding: 10px;
            }
            QPushButton#GameCloseButton:hover {
                background-color: rgba(60, 60, 60, 0.95);
            }
            QPushButton#GameCloseButton:pressed {
                background-color: rgba(20, 20, 20, 1.0);
            }
        """)
        self.game_close_button.setFixedSize(72, 72)
        self.game_close_button.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor))
        self.game_close_button.hide()
        self.game_close_button.clicked.connect(self.stop_application_UI)
        # --- END GAME CLOSE BUTTON ---

        # --- MIC BUTTON STYLES (NORMAL + TICK/GREEN), 50% LARGER ---
        self._mic_normal_style = """
            QPushButton#ImmersiveMicButton {
                font-size: 24px;
                color: white;
                background-color: rgba(40, 40, 40, 0.85);
                border: 2px solid rgba(100, 100, 100, 0.9);
                border-radius: 36px;
                padding: 12px;
            }
            QPushButton#ImmersiveMicButton:hover {
                background-color: rgba(60, 60, 60, 0.95);
            }
            QPushButton#ImmersiveMicButton:pressed {
                background-color: rgba(20, 20, 20, 1.0);
            }
        """
        self._mic_tick_style = """
            QPushButton#ImmersiveMicButton {
                font-size: 24px;
                color: white;
                background-color: rgba(30, 120, 60, 0.95);
                border: 2px solid rgba(80, 200, 120, 1.0);
                border-radius: 36px;
                padding: 12px;
            }
            QPushButton#ImmersiveMicButton:hover {
                background-color: rgba(40, 150, 80, 1.0);
            }
            QPushButton#ImmersiveMicButton:pressed {
                background-color: rgba(20, 90, 50, 1.0);
            }
        """

        # --- LOAD MIC ICON (STUDIO MIC) FROM SAME DIRECTORY AS THIS FILE ---
        self._mic_icon = None

        mic_icon_path = RES_DIR / "mic_studio.png"

        if mic_icon_path.exists():
            self._mic_icon = QtGui.QIcon(str(mic_icon_path))

        # --- NEW IMMERSIVE MODE LISTENING BUTTON SETUP ---
        # 50% larger: 48 -> 72, icon 24 -> 36
        self.immersive_mic_button = QtWidgets.QPushButton(self.content)
        self.immersive_mic_button.setObjectName("ImmersiveMicButton")
        self.immersive_mic_button.setToolTip("Start voice command")
        self.immersive_mic_button.setStyleSheet(self._mic_normal_style)
        self.immersive_mic_button.setFixedSize(72, 72)
        self.immersive_mic_button.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor))

        if self._mic_icon is not None:
            self.immersive_mic_button.setIcon(self._mic_icon)
            self.immersive_mic_button.setIconSize(QtCore.QSize(36, 36))
            self.immersive_mic_button.setText("")
        else:
            self.immersive_mic_button.setText("🎤")

        self.immersive_mic_button.hide()
        # --- END OF NEW IMMERSIVE BUTTON SETUP ---
        # --- NEW IMMERSIVE MODE LISTENING BUTTON SETUP ---
        # 50% larger: 48 -> 72, icon 24 -> 36
        self.immersive_mic_button = QtWidgets.QPushButton(self.content)
        self.immersive_mic_button.setObjectName("ImmersiveMicButton")
        self.immersive_mic_button.setToolTip("Start voice command")
        self.immersive_mic_button.setStyleSheet(self._mic_normal_style)
        self.immersive_mic_button.setFixedSize(72, 72)
        self.immersive_mic_button.setCursor(
            QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        )

        if self._mic_icon is not None:
            self.immersive_mic_button.setIcon(self._mic_icon)
            self.immersive_mic_button.setIconSize(QtCore.QSize(36, 36))
            self.immersive_mic_button.setText("")
        else:
            self.immersive_mic_button.setText("🎤")

        self.immersive_mic_button.hide()
        # --- END OF NEW IMMERSIVE BUTTON SETUP ---
        # --- USER MODE SING BUTTON (bottom-right, next to mic) ---
        self.user_sing_button = QtWidgets.QPushButton("Sing", self.content)
        self.user_sing_button.setObjectName("UserSingButton")
        self.user_sing_button.setCursor(
            QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        )
        self.user_sing_button.setStyleSheet(
            """
            QPushButton#UserSingButton {
                background-color: rgba(15,15,18,0.94);
                color: #f9fafb;
                border-radius: 24px;
                padding: 10px 20px;
                font-size: 14px;
                font-weight: 600;
                border: 1px solid #4b4b63;
            }
            QPushButton#UserSingButton:hover {
                background-color: rgba(35,35,45,0.98);
            }
            """
        )
        self.user_sing_button.hide()
        

        # --- NEW IMMERSIVE SING BUTTON (User mode only) ---
        self.immersive_sing_button = QtWidgets.QPushButton(self.content)
        self.immersive_sing_button.setObjectName("ImmersiveSingButton")
        self.immersive_sing_button.setToolTip("BeepBoop sings Jingle Bells")
        self.immersive_sing_button.setFixedSize(72, 72)
        self.immersive_sing_button.setCursor(
            QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        )

        # Same circular style as the mic button, but with a music vibe
        self.immersive_sing_button.setStyleSheet(
            """
            QPushButton#ImmersiveSingButton {
                font-size: 24px;
                color: white;
                background-color: rgba(88, 28, 135, 0.95);   /* purple-ish */
                border: 2px solid rgba(192, 132, 252, 1.0);
                border-radius: 36px;
                padding: 10px;
            }
            QPushButton#ImmersiveSingButton:hover {
                background-color: rgba(109, 40, 217, 1.0);
            }
            QPushButton#ImmersiveSingButton:pressed {
                background-color: rgba(76, 29, 149, 1.0);
            }
            """
        )

        # Use a music note emoji if you don't have an icon
        self.immersive_sing_button.setText("♫")
        self.immersive_sing_button.hide()
        # --- END IMMERSIVE SING BUTTON ---



        # --- NEW IMMERSIVE CANCEL BUTTON (SMALL CIRCLE OVERLAY), 50% LARGER ---
        self.immersive_cancel_button = QtWidgets.QPushButton("✗", self.content)
        self.immersive_cancel_button.setObjectName("ImmersiveCancelButton")
        self.immersive_cancel_button.setToolTip("Cancel voice command")
        self.immersive_cancel_button.setStyleSheet("""
            QPushButton#ImmersiveCancelButton {
                font-size: 22px;
                color: #f5c2c2;
                background-color: rgba(80, 20, 20, 0.9);
                border: 2px solid rgba(150, 50, 50, 0.95);
                border-radius: 30px;
                padding: 6px;
            }
            QPushButton#ImmersiveCancelButton:hover {
                background-color: rgba(110, 40, 40, 1.0);
            }
        """)
        self.immersive_cancel_button.setFixedSize(60, 60)
        self.immersive_cancel_button.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor))
        self.immersive_cancel_button.hide()
        # --- END OF IMMERSIVE CANCEL BUTTON SETUP ---
        # Track whether BeepBoop is sleeping (for user-mode bottom bar)
        self._is_sleeping = False
        # --- SING / JINGLE BELLS STATE ---
        self._is_singing = False
        self._pre_sing_expression = None
        self._sing_expr_guard = False  # prevents recursion when we ourselves set TALKING

        # --- USER MODE INPUT / WAKE CONTROLS (bottom-center) ---
        # Text input + send button (shown when awake)
        self.user_input_container = QtWidgets.QWidget(self.content)
        self.user_input_container.setObjectName("UserInputContainer")
        u_layout = QtWidgets.QHBoxLayout(self.user_input_container)
        u_layout.setContentsMargins(12, 8, 12, 8)
        u_layout.setSpacing(8)

        # Normal text input (shown when NOT listening)
        self.user_input_line = QtWidgets.QLineEdit(self.user_input_container)
        self.user_input_line.setPlaceholderText("Type your question…")
        self.user_input_line.setClearButtonEnabled(True)

        # Audio visualizer (shown while mic is listening)
        self.audio_visualizer = AudioVisualizer(self.user_input_container)
        self.audio_visualizer.hide()  # start hidden

        self.user_send_button = QtWidgets.QPushButton("➤", self.user_input_container)
        self.user_send_button.setCursor(
            QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        )

        # Put the visualizer in the same place as the text box.
        # Only one of them is visible at a time.
        u_layout.addWidget(self.user_input_line, 1)
        u_layout.addWidget(self.audio_visualizer, 1)
        u_layout.addWidget(self.user_send_button, 0)

        # Make index 0 (line) and 1 (visualizer) expand; send button stays fixed.
        u_layout.setStretch(0, 1)
        u_layout.setStretch(1, 1)



        self.user_input_container.setStyleSheet(
            """
            QWidget#UserInputContainer {
                background-color: rgba(15,15,18,0.94);
                border-radius: 18px;
                border: 1px solid #4b4b63;
            }
            QWidget#UserInputContainer QLineEdit {
                border: none;
                background: transparent;
                color: #f9fafb;
                font-size: 14px;
            }
            QWidget#UserInputContainer QPushButton {
                background: #a855f7;
                color: white;
                border-radius: 14px;
                padding: 6px 14px;
                font-size: 16px;
            }
            QWidget#UserInputContainer QPushButton:hover {
                background: #9333ea;
            }
            """
        )
        self.user_input_container.hide()

        # "Tap to wake BeepBoop" pill (shown when sleeping)
        self.user_wake_button = QtWidgets.QPushButton(
            "Tap to wake BeepBoop", self.content
        )
        self.user_wake_button.setObjectName("UserWakeButton")
        self.user_wake_button.setCursor(
            QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        )
        self.user_wake_button.setStyleSheet(
            """
            QPushButton#UserWakeButton {
                background-color: rgba(15,15,18,0.94);
                color: #f9fafb;
                border-radius: 24px;
                padding: 12px 24px;
                font-size: 15px;
                font-weight: 600;
                border: 1px solid #4b4b63;
            }
            QPushButton#UserWakeButton:hover {
                background-color: rgba(35,35,45,0.98);
            }
            """
        )
        self.user_wake_button.hide()

        # --- Connect UI Signals to Slots ---
        self.statusBarThin.toggleSidebarRequested.connect(self.toggleSidebar)
        
        self.sidebar.restartApplication.connect(self.restart_application)
        self.sidebar.toggleImmersiveMode.connect(self.toggle_immersive_mode)
        self.sidebar.toggleFullScreen.connect(self.toggle_fullscreen_via_button)
        # System window from sidebar
        self.sidebar.openSystemRequested.connect(self.show_system_window)



        # --- CLEAR MEMORY BUTTON (kept for wiring, hidden from UI) ---
        self.clear_memory_button = QtWidgets.QPushButton("Clear Memory")
        self.clear_memory_button.setStyleSheet("""
            QPushButton {
                background-color: #222;
                color: #e6e6e6;
                border: 1px solid #444;
                border-radius: 6px;
                padding: 4px 8px;
            }
            QPushButton:hover {
                background-color: #333;
            }
        """)
        # Add to the layout so it has a parent, but hide it so it
        # no longer appears in the top-right corner.
        self.statusBarThin.layout().addWidget(self.clear_memory_button)
        self.clear_memory_button.hide()
        # --- END CLEAR MEMORY BUTTON ---



        # immersive mic click


        self._sidebarOpen = False
        self._after_talk_next = None

        self._idleTimer = QtCore.QTimer(self)
        self._idleTimer.setSingleShot(True)

        self._update_fullscreen_button_text()

    # -------------------------------------------------------------
    # Helper: position the immersive sidebar button with margin
    # -------------------------------------------------------------
    def _position_immersive_sidebar_button(self):
        """
        Puts the floating sidebar button with a consistent margin
        from the top-left of the window in immersive mode.
        """
        self.logger.debug("_position_immersive_sidebar_button")

        if not (self._immersive_mode and not self._sidebarOpen):
            return
        margin = 24  # gap from top and left edges
        self.immersive_sidebar_button.move(margin, margin)
        self.immersive_sidebar_button.raise_()

    def _position_game_close_button(self):
        """
        Position the game close (X) button at the same place
        as the immersive sidebar button (top-left with margin).
        """
        self.logger.debug("_position_game_close_button")

        if not self._game_mode_active:
            return
        margin = 24
        self.game_close_button.move(margin, margin)
        self.game_close_button.raise_()

    # -------------------------------------------------------------
    # IMMERSIVE MODE TOGGLE
    # -------------------------------------------------------------
    @QtCore.pyqtSlot()
    def toggle_immersive_mode(self):
        """
        Hides or shows the bottom chat area, status bar, and immersive buttons.
        In immersive mode:
          - Chat bar is hidden
          - Top system bar is hidden
          - Floating sidebar button appears (top-left, circular)
          - Immersive mic button appears (bottom-right, circular)
        NOTE: If a game is active, immersive mode is effectively ignored
        in favour of full-screen game mode.
        """
        if self._game_mode_active:
            return
        
        self.logger.info("Togging immersive mode")

        is_chat_hidden = self.chat.isHidden()

        # Toggle chat vs immersive mic visibility
        self.chat.setVisible(is_chat_hidden)
        self.immersive_mic_button.setVisible(not is_chat_hidden)

        # Update immersive mode flag
        self._immersive_mode = not is_chat_hidden

        # Update Developer Mode
        settings.DEVELOPER_MODE = not self._immersive_mode
        self.logger.info(f"Global DEVELOPER_MODE set to: {settings.DEVELOPER_MODE}")

        # When entering User mode (immersive), ensure motors are stopped
        if self._immersive_mode and not HOME_TESTING:
            try:
                if self.motor_controller and self.motor_controller.ok:
                    self.logger.debug("User mode: stopping motors for safety.")
                    self.motor_controller.stop()
            except Exception as e:
                self.logger.error(f"Failed to stop motors on entering user mode: {e}")
        if self._immersive_mode:
            self.logger.debug("Immersive (User) mode active")

            self.statusBarThin.hide()
            if hasattr(self, "sound_direction_label"):
                self.sound_direction_label.hide()

            if self._sidebarOpen:
                self.immersive_sidebar_button.hide()
            else:
                self.immersive_sidebar_button.show()
                self._position_immersive_sidebar_button()

            # in User mode, show either wake button or input bar
            if self._is_sleeping:
                self.user_input_container.hide()
                self.user_wake_button.show()
            else:
                self.user_wake_button.hide()
                self.user_input_container.show()

            # Sing button is visible in User mode
            self.immersive_sing_button.show()

        else:
            self.logger.debug("Immersive mode disabled")

            self.statusBarThin.show()
            if hasattr(self, "sound_direction_label"):
                self.sound_direction_label.show()

            self.immersive_sidebar_button.hide()
            self._reset_immersive_mode_ui()

            # Hide user-mode widgets when back in Developer mode
            self.user_input_container.hide()
            self.user_wake_button.hide()

            # hide Sing button when returning to Developer mode
            self.immersive_sing_button.hide()


        self._update_immersive_button_text()
        self._layout_overlays()
        QtCore.QTimer.singleShot(0, self._layout_overlays)
    
    def _reset_immersive_mode_ui(self):
        """Restore the immersive microphone controls after voice input ends."""
        self.logger.debug("_reset_immersive_mode_ui")

        self.chat.exitVoiceMode()
        try:
            self.immersive_mic_button.clicked.disconnect()
        except TypeError:
            pass

        self.immersive_mic_button.setStyleSheet(self._mic_normal_style)
        if self._mic_icon is not None:
            self.immersive_mic_button.setIcon(self._mic_icon)
            self.immersive_mic_button.setIconSize(QtCore.QSize(36, 36))
            self.immersive_mic_button.setText("")
        else:
            self.immersive_mic_button.setIcon(QtGui.QIcon())
            self.immersive_mic_button.setText("🎤")

        if self.onMicStart is not None:
            self.immersive_mic_button.clicked.connect(self.onMicStart)

        self.immersive_cancel_button.hide()
        # Also ensure the user-mode visualizer is reset back to text input
        self._set_user_voice_visualizer_active(False)


    # --- SING / JINGLE BELLS HELPERS ---------------------------------
    def _update_sing_button_appearance(self):
        """
        Refresh the Sing / stop button visuals (both immersive + any future
        user-mode buttons) based on self._is_singing.
        This just re-applies the scaling/styles which look at self._is_singing.
        """
        self._apply_ui_scale()

    def _set_user_voice_visualizer_active(self, active: bool) -> None:
        """
        In User (immersive) mode, swap the bottom text box for the
        audio visualizer while STT is listening.

        The purple send button STAYS visible, but in listening mode it:
          - uses the mic_studio.png icon
          - behaves like the ✓ (confirm) button.
        """
        if not hasattr(self, "audio_visualizer"):
            return

        if active:
            # Hide text input, show visualizer in its place
            self.user_input_line.hide()
            self.audio_visualizer.show()
            self.audio_visualizer.start_animation()

            # Turn the send button into a 'confirm voice' button
            if hasattr(self, "user_send_button"):
                try:
                    # Clear any previous connections so we don't double-connect
                    self.user_send_button.clicked.disconnect()
                except TypeError:
                    pass

                # Use the same mic icon as the big immersive button
                if self._mic_icon is not None:
                    self.user_send_button.setIcon(self._mic_icon)
                    self.user_send_button.setIconSize(QtCore.QSize(20, 20))
                    self.user_send_button.setText("")
                else:
                    # Fallback to a tick if the PNG is missing
                    self.user_send_button.setIcon(QtGui.QIcon())
                    self.user_send_button.setText("✓")

                # Same behaviour as the tick button (confirm STT)
                if self.onMicConfirm is not None:
                    self.user_send_button.clicked.connect(self.onMicConfirm)

        else:
            # Leave listening mode: hide visualizer, show text again
            self.audio_visualizer.stop_animation()
            self.audio_visualizer.hide()
            self.user_input_line.show()

            # Restore send button to normal '➤' look (no special click handler)
            if hasattr(self, "user_send_button"):
                try:
                    self.user_send_button.clicked.disconnect()
                except TypeError:
                    pass
                self.user_send_button.setIcon(QtGui.QIcon())
                self.user_send_button.setText("➤")



    @QtCore.pyqtSlot()
    def restart_application(self):
        """
        Restarts the application.
        """

        self.logger.info("Application restart requested.")
        
        self.close()
        os.execl(sys.executable, sys.executable, *sys.argv)




    @QtCore.pyqtSlot(str)
    def launch_application_UI(self):
        """
        Launches a selected application (game) in full-screen mode.
        In User mode, this also hides the tap-to-wake button and
        the user text input bar.
        """
        self.logger.debug("launch_application_UI")


        # Stop global BGM when any game is launched
        if getattr(self, "_bgm_playing", False):
            self.stop_bgm()
            # If System window is open, ensure button text is updated
            if self._system_bgm_button is not None:
                self._system_bgm_button.setText("Play BGM")


        # Mark that a game is active so other UI (like sidebar) knows
        self._game_mode_active = True

        # Hide main content widgets
        self.face.hide()
        self.chat.hide()
        self.camera_preview.hide()

        # Hide UI chrome
        self.statusBarThin.hide()
        self.sidebar.hide()
        self.scrim.hide()
        self._sidebarOpen = False

        # Hide immersive floating controls
        self.immersive_sidebar_button.hide()
        self.immersive_mic_button.hide()
        self.immersive_cancel_button.hide()
        # hide Sing button while a game is running
        self.immersive_sing_button.hide()

        # Hide user-mode bottom controls (tap-to-wake & input bar)
        if hasattr(self, "user_input_container"):
            self.user_input_container.hide()
        if hasattr(self, "user_wake_button"):
            self.user_wake_button.hide()

        # Show game container and close button
        self.application_container.show()
        self.game_close_button.show()
        self._layout_overlays()


    @QtCore.pyqtSlot(np.ndarray)
    def update_application_camera_view(self, frame: np.ndarray):
        """
        Display application (game) camera frames as full-screen as possible.
        """
        self.logger.debug("update_application_camera_view")

        h, w = frame.shape[:2]
        bytes_per_line = frame.strides[0]
        qt_image = QtGui.QImage(frame.data, w, h, bytes_per_line,
                                QtGui.QImage.Format.Format_BGR888)
        pixmap = QtGui.QPixmap.fromImage(qt_image)

        # Target size: use the whole application_container area
        target_size = self.application_container.size()
        if not target_size.isValid() or target_size.width() == 0 or target_size.height() == 0:
            # Fallbacks if layout has not fully propagated sizes yet
            target_size = self.content.size()
            if not target_size.isValid() or target_size.width() == 0:
                target_size = self.size()

        scaled = pixmap.scaled(
            target_size,
            QtCore.Qt.AspectRatioMode.KeepAspectRatio,
            QtCore.Qt.TransformationMode.SmoothTransformation
        )

        self.application_camera_view.setPixmap(scaled)
        self.application_camera_view.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

    @QtCore.pyqtSlot(np.ndarray)
    def update_application_meme_view(self, frame: np.ndarray):
        """
        
        """
        self.logger.debug("update_application_meme_view")

        qt_image = QtGui.QImage(frame.data, frame.shape[1], frame.shape[0],
                                frame.strides[0], QtGui.QImage.Format.Format_BGR888)
        self.application_meme_view.setPixmap(
            QtGui.QPixmap.fromImage(qt_image).scaled(
                self.application_meme_view.size(),
                QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                QtCore.Qt.TransformationMode.SmoothTransformation))
    
    @QtCore.pyqtSlot(np.ndarray)
    def update_camera_preview(self, frame: np.ndarray):
        """
        Updates the preview of the bot's camera.
        """
        self.logger.debug("update_camera_preview")

        if not self.camera_preview.isVisible():
            self.face.hide()
            self.camera_preview.show()

        h, w, ch = frame.shape
        bytes_per_line = ch * w
        img = QtGui.QImage(frame.data, w, h, bytes_per_line,
                        QtGui.QImage.Format.Format_BGR888)
        pix = QtGui.QPixmap.fromImage(img)
        self.camera_preview.setPixmap(pix)

    @QtCore.pyqtSlot()
    def stop_application_UI(self):
        """
        Quits a selected application and resets to the bot's base form.
        """
        self.logger.debug("stop_application_UI")

        # Game no longer active
        self._game_mode_active = False

        self.application_container.hide()
        self.game_close_button.hide()

        # Restore main UI
        self.face.show()

        if self._immersive_mode:
            # In User mode, we keep the big immersive mic + bottom bar,
            # not the developer ChatArea.
            self.chat.hide()
            self.immersive_mic_button.show()
            self.statusBarThin.hide()

            if not self._sidebarOpen:
                self.immersive_sidebar_button.show()
            else:
                self.immersive_sidebar_button.hide()

            # restore Sing button in User mode
            self.immersive_sing_button.show()

            # restore tap-to-wake vs input bar based on sleep state
            if hasattr(self, "user_input_container") and hasattr(self, "user_wake_button"):
                if getattr(self, "_is_sleeping", False):
                    self.user_input_container.hide()
                    self.user_wake_button.show()
                else:
                    self.user_wake_button.hide()
                    self.user_input_container.show()

        else:
            # Developer mode: normal chat at the bottom, no user bar
            self.chat.show()
            self.immersive_mic_button.hide()
            self.statusBarThin.show()
            self.immersive_sidebar_button.hide()

            # Ensure user-mode widgets are hidden in Developer mode
            if hasattr(self, "user_input_container"):
                self.user_input_container.hide()
            if hasattr(self, "user_wake_button"):
                self.user_wake_button.hide()

        self._layout_overlays()

    @QtCore.pyqtSlot()
    def update_sound_direction(self, text: str):
        if not hasattr(self, "sound_direction_label"):
            return
        if self._immersive_mode:
            # In immersive mode the bar is hidden anyway,
            # but we keep the label value up to date internally.
            return

        # Format: "Sound: 123°"
        self.sound_direction_label.setText(f"Sound: {text}°")


    def reset_idle_timer(self):
        """
        Resets the bot's idle timer.
        """
        self.logger.debug("reset_idle_timer")

        self._idleTimer.start(INACTIVITY_MS)
    def set_robot_expression(self, expr: Expression):
        """
        Sets the robot's expression visually.
        """

        if self.face.currentExpression == expr and self._initial_state_set:
            return


        self.face.setExpression(expr)
        self.statusBarThin.setExpressionText(expr.value)
        
        self.logger.info(f"UI Expression set to {expr}.")

        if not self._initial_state_set:
            def initial_kickstart():
                self.face.hide()
                self.face.show()
            QtCore.QTimer.singleShot(50, initial_kickstart)
            self._initial_state_set = True


    def keyPressEvent(self, event: QtGui.QKeyEvent):
        """
        Handles the event where a key is pressed.

        In User mode (immersive UI), keyboard motor control is disabled;
        arrow keys will NOT move the robot.
        """

        self.logger.debug(f"Key Pressed: {event.key()}")

        # If video is playing, let 'Q' stop the video and ignore other keys.
        if getattr(self, "_video_mode_active", False):
            if event.key() == QtCore.Qt.Key.Key_Q:
                self.logger.info("Q pressed: stopping video playback.")
                self.stop_video_playback()
            # While video is playing, no motor / servo / other key handling.
            return
        
        # ignore if typing in chat
        if self.chat.inputLine.hasFocus():
            self.logger.debug("Chat input has focus. Ignoring key.")
            super().keyPressEvent(event)
            return


        # user mode
        if not settings.DEVELOPER_MODE:
            super().keyPressEvent(event)
            return
        
        # handle HOME_TESTING
        if HOME_TESTING:
            super().keyPressEvent(event)
            return

        # check if motor or servos availale
        motor_is_ready = (self.motor_controller is not None and self.motor_controller.ok)
        servo_is_ready = (self.servo_controller is not None and self.servo_controller.ok)

        if servo_is_ready:
            self.logger.debug(f"SERVO IS READY") 

        # if none available
        if not motor_is_ready and not servo_is_ready:
            self.logger.debug("No hardware controllers are ready/active.")
            super().keyPressEvent(event)
            return

        # process Keys
        key = event.key()
        self.logger.debug(f"Processing hardware command for key: {key}") 

        # Motor Commands
        if key == QtCore.Qt.Key.Key_Up and motor_is_ready:
            self.motor_controller.forward()
        elif key == QtCore.Qt.Key.Key_Down and motor_is_ready:
            self.motor_controller.backward()
        elif key == QtCore.Qt.Key.Key_Left and motor_is_ready:
            self.motor_controller.rotate_right()
        elif key == QtCore.Qt.Key.Key_Right and motor_is_ready:
            self.motor_controller.rotate_left()
        
        # servo Commands
        elif key == QtCore.Qt.Key.Key_Alt and servo_is_ready:
            self.servo_controller.arms_forward()
        elif key == QtCore.Qt.Key.Key_Control and servo_is_ready:
            self.servo_controller.arms_back()
        
        # emote !
        elif key == QtCore.Qt.Key.Key_F and servo_is_ready:
            self.movement.dance.start_dance()

        # key not recognized or hardware for that key is missing

        else:
            super().keyPressEvent(event)



    def keyReleaseEvent(self, event: QtGui.QKeyEvent):
        """
        Handles the event where a key is released.
        """

        if (self.chat.inputLine.hasFocus() or 
            (not HOME_TESTING and not self.motor_controller.ok)):
            super().keyReleaseEvent(event)
            return
        
        arrow_keys = [
            QtCore.Qt.Key.Key_Up,
            QtCore.Qt.Key.Key_Down,
            QtCore.Qt.Key.Key_Left,
            QtCore.Qt.Key.Key_Right,
        ]

        if event.key() in arrow_keys and (not event.isAutoRepeat()
                                          and not HOME_TESTING):
            self.motor_controller.stop()
        else:
            super().keyReleaseEvent(event)

    def _compute_ui_scale(self) -> float:
        """
        Compute a global UI scale factor from the current window size.
        Small windows stay at scale=1; fullscreen gets >1 so everything looks bigger.
        """
        w = max(1, self.width())
        h = max(1, self.height())
        scale_w = w / float(self._base_ui_width)
        scale_h = h / float(self._base_ui_height)
        scale = min(scale_w, scale_h)
        scale = max(self._ui_scale_min, min(self._ui_scale_max, scale))
        return scale
    def _apply_ui_scale(self) -> None:
        """
        Push the current UI scale to child widgets that support scaling.
        """
        scale = self._ui_scale

        # Top thin status bar (hamburger + expression text)
        if hasattr(self, "statusBarThin") and self.statusBarThin is not None:
            if hasattr(self.statusBarThin, "setScale"):
                self.statusBarThin.setScale(scale)
        # Extra labels in system bar (sound direction + memory status)
        if hasattr(self, "sound_direction_label") and self.sound_direction_label is not None:
            self.sound_direction_label.setStyleSheet(
                f"color: #cccccc; padding-right: 12px; font-size: {int(13 * scale)}px;"
            )

        if hasattr(self, "memory_status_label") and self.memory_status_label is not None:
            self.memory_status_label.setStyleSheet(
                f"color: #88ff88; padding-right: 12px; font-size: {int(12 * scale)}px;"
            )


        # Sidebar (button font size, etc.)
        if hasattr(self, "sidebar") and self.sidebar is not None:
            if hasattr(self.sidebar, "setScale"):
                self.sidebar.setScale(scale)

        # Chat area (dev mode footer)
        if hasattr(self, "chat") and self.chat is not None:
            if hasattr(self.chat, "setScale"):
                self.chat.setScale(scale)

        # History dialog (bubbles + header buttons)
        if hasattr(self, "history_panel") and self.history_panel is not None:
            if hasattr(self.history_panel, "setScale"):
                self.history_panel.setScale(scale)

        # FLOATING IMMERSIVE BUTTONS (sidebar / mic / cancel / game-close)
        # Base sizes: 72x72 for big circles, 60x60 for cancel.
        base_big = 72
        base_cancel = 60

        # Immersive sidebar button (≡)
        if hasattr(self, "immersive_sidebar_button") and self.immersive_sidebar_button is not None:
            size = int(base_big * scale)
            radius = size // 2
            self.immersive_sidebar_button.setFixedSize(size, size)
            self.immersive_sidebar_button.setStyleSheet(
                f"""
                QPushButton#ImmersiveSidebarButton {{
                    font-size: {int(24 * scale)}px;
                    color: white;
                    background-color: rgba(40, 40, 40, 0.85);
                    border: 2px solid rgba(100, 100, 100, 0.9);
                    border-radius: {radius}px;
                    padding: 10px;
                }}
                QPushButton#ImmersiveSidebarButton:hover {{
                    background-color: rgba(60, 60, 60, 0.95);
                }}
                QPushButton#ImmersiveSidebarButton:pressed {{
                    background-color: rgba(20, 20, 20, 1.0);
                }}
                """
            )

        # Game close button (✕) – same style as immersive sidebar button
        if hasattr(self, "game_close_button") and self.game_close_button is not None:
            size = int(base_big * scale)
            radius = size // 2
            self.game_close_button.setFixedSize(size, size)
            self.game_close_button.setStyleSheet(
                f"""
                QPushButton#GameCloseButton {{
                    font-size: {int(24 * scale)}px;
                    color: white;
                    background-color: rgba(40, 40, 40, 0.85);
                    border: 2px solid rgba(100, 100, 100, 0.9);
                    border-radius: {radius}px;
                    padding: 10px;
                }}
                QPushButton#GameCloseButton:hover {{
                    background-color: rgba(60, 60, 60, 0.95);
                }}
                QPushButton#GameCloseButton:pressed {{
                    background-color: rgba(20, 20, 20, 1.0);
                }}
                """
            )

        # Immersive mic button
        if hasattr(self, "immersive_mic_button") and self.immersive_mic_button is not None:
            size = int(base_big * scale)
            radius = size // 2
            icon_size = int(36 * scale)
            self.immersive_mic_button.setFixedSize(size, size)
            # keep existing normal / tick styles but update radius + font size
            # Normal style:
            self._mic_normal_style = f"""
                QPushButton#ImmersiveMicButton {{
                    font-size: {int(24 * scale)}px;
                    color: white;
                    background-color: rgba(40, 40, 40, 0.85);
                    border: 2px solid rgba(100, 100, 100, 0.9);
                    border-radius: {radius}px;
                    padding: 12px;
                }}
                QPushButton#ImmersiveMicButton:hover {{
                    background-color: rgba(60, 60, 60, 0.95);
                }}
                QPushButton#ImmersiveMicButton:pressed {{
                    background-color: rgba(20, 20, 20, 1.0);
                }}
            """
            # Tick style:
            self._mic_tick_style = f"""
                QPushButton#ImmersiveMicButton {{
                    font-size: {int(24 * scale)}px;
                    color: white;
                    background-color: rgba(30, 120, 60, 0.95);
                    border: 2px solid rgba(80, 200, 120, 1.0);
                    border-radius: {radius}px;
                    padding: 12px;
                }}
                QPushButton#ImmersiveMicButton:hover {{
                    background-color: rgba(40, 150, 80, 1.0);
                }}
                QPushButton#ImmersiveMicButton:pressed {{
                    background-color: rgba(20, 90, 50, 1.0);
                }}
            """
            # If we're in normal mode, ensure the style is applied now
            if self.immersive_mic_button.text() == "" or self.immersive_mic_button.text() == "🎤":
                self.immersive_mic_button.setStyleSheet(self._mic_normal_style)
            # Update icon size if present
            if self._mic_icon is not None:
                self.immersive_mic_button.setIconSize(QtCore.QSize(icon_size, icon_size))
        # Sing button (♫ / ✕) – same base size as mic button, colours depend on singing state
        if hasattr(self, "immersive_sing_button") and self.immersive_sing_button is not None:
            size = int(base_big * scale)
            radius = size // 2
            self.immersive_sing_button.setFixedSize(size, size)

            if getattr(self, "_is_singing", False):
                # Red stop button while singing
                print("MAKING RED STOP BUTTON")
                self.immersive_sing_button.setStyleSheet(
                    f"""
                    QPushButton#ImmersiveSingButton {{
                        font-size: {int(24 * scale)}px;
                        color: #ffecec;
                        background-color: rgba(120, 20, 20, 0.98);
                        border: 2px solid #ff8080;
                        border-radius: {radius}px;
                        padding: 10px;
                    }}
                    QPushButton#ImmersiveSingButton:hover {{
                        background-color: rgba(160, 40, 40, 1.0);
                    }}
                    QPushButton#ImmersiveSingButton:pressed {{
                        background-color: rgba(90, 20, 20, 1.0);
                    }}
                    """
                )
                self.immersive_sing_button.setText("✕")
            else:
                print("NORMAL PURPLE BUTTON")
                # Normal purple 'Sing' button
                self.immersive_sing_button.setStyleSheet(
                    f"""
                    QPushButton#ImmersiveSingButton {{
                        font-size: {int(24 * scale)}px;
                        color: white;
                        background-color: rgba(88, 28, 135, 0.95);
                        border: 2px solid rgba(192, 132, 252, 1.0);
                        border-radius: {radius}px;
                        padding: 10px;
                    }}
                    QPushButton#ImmersiveSingButton:hover {{
                        background-color: rgba(109, 40, 217, 1.0);
                    }}
                    QPushButton#ImmersiveSingButton:pressed {{
                        background-color: rgba(76, 29, 149, 1.0);
                    }}
                    """
                )
                self.immersive_sing_button.setText("♫")


        # Immersive cancel button (small circle over mic)
        if hasattr(self, "immersive_cancel_button") and self.immersive_cancel_button is not None:
            size = int(base_cancel * scale)
            radius = size // 2
            self.immersive_cancel_button.setFixedSize(size, size)
            self.immersive_cancel_button.setStyleSheet(
                f"""
                QPushButton#ImmersiveCancelButton {{
                    font-size: {int(22 * scale)}px;
                    color: #f5c2c2;
                    background-color: rgba(80, 20, 20, 0.9);
                    border: 2px solid rgba(150, 50, 50, 0.95);
                    border-radius: {radius}px;
                    padding: 6px;
                }}
                QPushButton#ImmersiveCancelButton:hover {{
                    background-color: rgba(110, 40, 40, 1.0);
                }}
                """
            )

        # USER-MODE bottom controls: input + wake button fonts
        if hasattr(self, "user_input_container") and self.user_input_container is not None:
            # Just tweak font sizes inside, container geometry is handled in _layout_overlays
            self.user_input_container.setStyleSheet(
                f"""
                QWidget#UserInputContainer {{
                    background-color: rgba(15,15,18,0.94);
                    border-radius: 18px;
                    border: 1px solid #4b4b63;
                }}
                QWidget#UserInputContainer QLineEdit {{
                    border: none;
                    background: transparent;
                    color: #f9fafb;
                    font-size: {int(14 * scale)}px;
                }}
                QWidget#UserInputContainer QPushButton {{
                    background: #a855f7;
                    color: white;
                    border-radius: 14px;
                    padding: 6px 14px;
                    font-size: {int(16 * scale)}px;
                }}
                QWidget#UserInputContainer QPushButton:hover {{
                    background: #9333ea;
                }}
                """
            )

        if hasattr(self, "user_wake_button") and self.user_wake_button is not None:
            self.user_wake_button.setStyleSheet(
                f"""
                QPushButton#UserWakeButton {{
                    background-color: rgba(15,15,18,0.94);
                    color: #f9fafb;
                    border-radius: 24px;
                    padding: 12px 24px;
                    font-size: {int(15 * scale)}px;
                    font-weight: 600;
                    border: 1px solid #4b4b63;
                }}
                QPushButton#UserWakeButton:hover {{
                    background-color: rgba(35,35,45,0.98);
                }}
                """
            )

    def resizeEvent(self, e):
        """
        Called whenever the main window is resized.
        We recompute a global UI scale and apply it, then relayout overlays.
        """
        self.logger.debug("resizeEvent")
        super().resizeEvent(e)

        # If video is playing, keep the video label full-window
        if self._video_mode_active and self.video_label is not None:
            self.video_label.setGeometry(0, 0, self.width(), self.height())

        self._ui_scale = self._compute_ui_scale()
        self._apply_ui_scale()
        self._layout_overlays()

    def closeEvent(self, event):
        """Notify the controller so its workers stop before the window closes."""
        self.closing.emit()
        super().closeEvent(event)



    def _layout_overlays(self):
        """Position overlays and controls to match the current window state."""
        self.logger.debug("_layout_overlays")

        # If a game is running, only position the game close button
        if self._game_mode_active:
            self.game_close_button.show()
            self._position_game_close_button()
            return

        bar_h = 0 if self._immersive_mode else self.statusBarThin.height()

        self.scrim.setGeometry(0, bar_h, self.width(), self.height() - bar_h)
        open_width = max(320, int(self.width() * 0.28))
        width_now = open_width if self._sidebarOpen else 0
        self.sidebar.setGeometry(0, bar_h, width_now, self.height() - bar_h)

        # Floating sidebar button: positioned via helper (margin from corner)
        self._position_immersive_sidebar_button()

        c_w = self.content.width()
        c_h = self.content.height()
        margin = 20

        mic_size = self.immersive_mic_button.size()
        mic_x = c_w - mic_size.width() - margin
        mic_y = c_h - mic_size.height() - margin
        self.immersive_mic_button.move(mic_x, mic_y)
        self.immersive_mic_button.raise_()


        cancel_size = self.immersive_cancel_button.size()
        gap = 12  # vertical separation between cancel and mic/tick

        # Center the cancel button horizontally above the mic/tick button
        cancel_x = mic_x + (mic_size.width() - cancel_size.width()) // 2
        cancel_y = mic_y - cancel_size.height() - gap

        self.immersive_cancel_button.move(cancel_x, cancel_y)
        self.immersive_cancel_button.raise_()
        # --- Position Sing button to the left of the mic in User mode ---
        if self._immersive_mode:
            sing_size = self.immersive_sing_button.size()
            sing_gap = 16  # horizontal gap between Sing and Mic
            sing_x = mic_x - sing_size.width() - sing_gap
            sing_y = mic_y
            self.immersive_sing_button.move(sing_x, sing_y)

            # Hide Sing button while chat history / "chat window" overlay is open
            if self._history_mode_active:
                self.immersive_sing_button.hide()
            else:
                self.immersive_sing_button.show()
                self.immersive_sing_button.raise_()
        else:
            # In Developer mode Sing button is hidden anyway
            self.immersive_sing_button.hide()



        # --- User-mode bottom-center input / wake controls ---
        if self._immersive_mode:
            c_w = self.content.width()
            c_h = self.content.height()
            max_width = min(c_w - 40, 640)

            # Align the bottom of the user controls with the mic button bottom
            mic_bottom = mic_y + mic_size.height()

            # Position text input bar when visible
            if self.user_input_container.isVisible():
                h = self.user_input_container.sizeHint().height()
                self.user_input_container.setGeometry(
                    (c_w - max_width) // 2,
                    mic_bottom - h,   # same bottom Y as mic button
                    max_width,
                    h,
                )
                self.user_input_container.raise_()

            # Position wake button when visible
            if self.user_wake_button.isVisible():
                h2 = self.user_wake_button.sizeHint().height()
                w2 = min(self.user_wake_button.sizeHint().width(), max_width)
                self.user_wake_button.setGeometry(
                    (c_w - w2) // 2,
                    mic_bottom - h2,  # same bottom Y as mic button
                    w2,
                    h2,
                )
                self.user_wake_button.raise_()
        else:
            # In Developer mode these user-mode widgets are hidden
            self.user_input_container.hide()
            self.user_wake_button.hide()
            self.user_sing_button.hide()
        # --- If history view is active, lay out the history overlay + padding ---
        if hasattr(self, "history_panel"):
            if self._history_mode_active:
                # History overlay covers the entire content area (face/camera/chat).
                c_w = self.content.width()
                c_h = self.content.height()
                self.history_panel.setGeometry(0, 0, c_w, c_h)
                self.history_panel.show()
                self.history_panel.raise_()

                # In User (immersive) mode, keep the bottom input + mic controls
                if self._immersive_mode:
                    if self.user_input_container.isVisible():
                        self.user_input_container.raise_()
                    if self.user_wake_button.isVisible():
                        self.user_wake_button.raise_()
                    if self.immersive_mic_button.isVisible():
                        self.immersive_mic_button.raise_()
                    if self.immersive_cancel_button.isVisible():
                        self.immersive_cancel_button.raise_()
                    # Sing button is intentionally hidden in history mode


            else:
                self.history_panel.hide()

            self._update_history_bottom_padding()

        # --- Applications overlay (full-page) ---
        if hasattr(self, "apps_panel"):
            if self._apps_mode_active:
                c_w = self.content.width()
                c_h = self.content.height()
                self.apps_panel.setGeometry(0, 0, c_w, c_h)
                self.apps_panel.show()
                self.apps_panel.raise_()
            else:
                self.apps_panel.hide()




    def _update_history_bottom_padding(self):
        """
        Adjusts the chat history's bottom padding so that floating UI controls
        (immersive mic button + user-mode input/wake bar) do not cover the
        last messages.

        - In Developer mode: no extra padding (ChatArea lives in the footer).
        - In User (immersive) mode: reserve the area occupied by overlays.
        """
        if not hasattr(self, "history_panel"):
            return

        # If history is not being shown, no padding needed.
        if not self._history_mode_active:
            self.history_panel.set_bottom_padding(0)
            return

        # Developer mode: ChatArea sits below the scroll area already.
        if not self._immersive_mode:
            self.history_panel.set_bottom_padding(0)
            return

        # User (immersive) mode: floating mic + bottom bar sit on top of content.
        c_h = self.content.height()
        overlay_top = c_h

        for w in (self.user_input_container, self.user_wake_button, self.immersive_mic_button):
            if w.isVisible():
                overlay_top = min(overlay_top, w.geometry().top())

        if overlay_top >= c_h:
            padding = 0
        else:
            # Space from the overlay's top down to the bottom, plus a small gap
            padding = max(0, c_h - overlay_top + 12)

        self.history_panel.set_bottom_padding(padding)

    def toggleSidebar(self, force_close: bool = False):
        """Open or close the sidebar, optionally forcing it closed."""
        self.logger.debug(f"toggleSidebar: force_close - {force_close}")

        if self._game_mode_active:
            # No sidebar while in game mode
            return

        want_open = not self._sidebarOpen if not force_close else False
        bar_h = 0 if self._immersive_mode else self.statusBarThin.height()
        full_w = max(320, int(self.width() * 0.28))
        full_h = self.height() - bar_h
        start_rect = self.sidebar.geometry()
        end_rect = (
            QtCore.QRect(0, bar_h, full_w, full_h)
            if want_open
            else QtCore.QRect(start_rect.x(), start_rect.y(), 0, start_rect.height())
        )

        if want_open:
            self.scrim.show()
            self.scrim.raise_()
            self.sidebar.show()
            self.sidebar.raise_()
            if self._immersive_mode:
                self.immersive_sidebar_button.hide()
        else:
            pass

        anim = QtCore.QPropertyAnimation(self.sidebar, b"geometry", self)
        anim.setDuration(220)
        anim.setStartValue(start_rect)
        anim.setEndValue(end_rect)
        anim.setEasingCurve(QtCore.QEasingCurve.Type.InOutCubic)
        if not want_open:
            anim.finished.connect(lambda: (self.sidebar.hide(), self.scrim.hide()))
        anim.start()

        self._sidebarOpen = want_open

        if self._immersive_mode:
            if self._sidebarOpen:
                self.immersive_sidebar_button.hide()
            else:
                self.immersive_sidebar_button.show()
                self._position_immersive_sidebar_button()
        else:
            self.statusBarThin.setHamburgerState(self._sidebarOpen)


    def isFullScreen(self):
        """
        Returns the fullscreen status of the bot.
        """
        self.logger.debug("isFullScreen")

        return bool(self.windowState() & QtCore.Qt.WindowState.WindowFullScreen)

    def _update_immersive_button_text(self):
        """
        Sync the sidebar's immersive toggle with the current immersive state.
        """
        self.logger.debug("_update_immersive_button_text")

        if hasattr(self, "sidebar") and hasattr(self.sidebar, "setImmersiveChecked"):
            self.sidebar.setImmersiveChecked(self._immersive_mode)


    def _update_fullscreen_button_text(self):
        """
        Updates the sidebar's fullscreen selection text.
        """
        self.logger.debug("_update_fullscreen_button_text")

        if hasattr(self, "sidebar"):
            text = "Exit Full Screen" if self.isFullScreen() else "Enter Full Screen"
            self.sidebar.btn_fullscreen.setText(text)

    def toggle_fullscreen_via_button(self):
        """
        Toggle the fullscreen mode of the UI upon button press.
        """
        self.logger.debug("toggle_fullscreen_via_button")

        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def changeEvent(self, e):
        """Refresh window state controls after a window state change."""

        super().changeEvent(e)
        if e.type() == QtCore.QEvent.Type.WindowStateChange:
            self._update_fullscreen_button_text()

        
    def showFailedLLM(self, reason):
        """
        Used when the LLM fails - returns the bot to idle and displays the
        failure's reason.
        """
        self.logger.debug("showFailedLLM")

        if reason:
            # Also log the error in the chat window as a bot message
            self.append_chat_message("bot", reason)

        QtWidgets.QToolTip.showText(
            self.mapToGlobal(QtCore.QPoint(20, 60)), reason, self
        )
        self.set_robot_expression(Expression.IDLE)


    def set_chat_text(self, text):
        """
        Updates the text in the input for the bot's chat window.
        """
        self.logger.debug(f"set_chat_text: text = {text}")

        self.chat.inputLine.setText(text)

    def showRobotText(self, expr: Expression, text: str):
        """
        Old behaviour was to put the reply in ChatArea.
        Now Chat History handles display; this just sets the expression.
        """
        self.logger.debug("showRobotText")
        self.set_robot_expression(expr)


    def sleep_to_idle(self):
        """
        Updates the UI to disable the sleeping state and turn to being idle.
        """
        self.logger.debug("sleep_to_idle")

        self._is_sleeping = False
        QtCore.QTimer.singleShot(0, lambda: self.chat.setSleepingUI(False))

        # In User mode, swap wake button -> input bar
        if self._immersive_mode:
            self.user_wake_button.hide()
            self.immersive_mic_button.show()
            self.user_input_container.show()
            self._layout_overlays()


    def show_sleep(self):
        """
        Updates the UI to show the bot is sleeping.
        """
        self.logger.debug("show_sleep")

        self._is_sleeping = True
        self.chat.setSleepingUI(True)
        self.set_robot_expression(Expression.SLEEP)
        self.reset_idle_timer()

        # In User mode, show wake button instead of input bar
        if self._immersive_mode:
            self.user_input_container.hide()
            self.immersive_mic_button.hide()
            self.user_wake_button.show()
            self._layout_overlays()


    def begin_STT_display(self):
        """
        Set the robot's expression and UI once STT listening has began.
        """
        self.logger.debug("begin_STT_display")

        self.set_robot_expression(Expression.LISTENING)
        self.chat.enterVoiceMode()

        # In User mode, swap text box -> visualizer
        if self._immersive_mode:
            self._set_user_voice_visualizer_active(True)

        try:
            self.immersive_mic_button.clicked.disconnect()
        except TypeError:
            pass

        self.immersive_mic_button.setIcon(QtGui.QIcon())
        self.immersive_mic_button.setText("✓")
        self.immersive_mic_button.setStyleSheet(self._mic_tick_style)
        self.immersive_mic_button.clicked.connect(self.onMicConfirm)

        if not self.chat.isVisible():
            self.immersive_cancel_button.show()
            self._layout_overlays()

    @QtCore.pyqtSlot(float)
    def update_mic_visualizer_level(self, level: float):
        """
        Receives mic loudness from AudioController and pushes it into
        the User-mode visualizer.
        """
        if hasattr(self, "audio_visualizer") and self.audio_visualizer.isVisible():
            self.audio_visualizer.set_level(level)

    
    def update_with_delay(self, time: int, func):
        QtCore.QTimer.singleShot(time, func)

    def show_STT_cancelled(self, reason: str):
        """
        Resets the immersive UI, and displays the reason the STT was cancelled.
        """
        self.logger.debug("show_STT_cancelled")

        self._reset_immersive_mode_ui()
        self.set_robot_expression(Expression.IDLE)
        if reason and reason not in ("cancelled", "noaudio"):
            QtWidgets.QToolTip.showText(
                self.mapToGlobal(QtCore.QPoint(20, 60)),
                f"STT error: {reason}",
                self,
            )


    # this function may become obselete but keeping it for the moment
    def update_LLM_thinking(self):
        """
        Makes the bot have a thinking expression. Used while LLM is producing
        an output.
        """
        self.logger.debug("update_LLM_thinking")

        self.set_robot_expression(Expression.THINKING)
        self.reset_idle_timer()
        # After STT completes successfully and LLM starts thinking,
        # return the bottom bar to text mode.
        if self._immersive_mode:
            self._set_user_voice_visualizer_active(False)


    def append_chat_message(self, sender: str, text: str):
        """
        Append a message to the Chat History panel (if it exists).

        sender: "user" or "bot"
        text: message content
        """
        self.logger.debug(f"append_chat_message sender={sender}, text={text!r}")

        if hasattr(self, "history_panel") and self.history_panel is not None:
            self.history_panel.append_message(sender, text)
    @QtCore.pyqtSlot()
    def show_history_dialog(self, conversation_history: list[dict]):
        """
        Show the embedded conversation history panel inside the main window.
        ...
        """
        self.logger.debug("show_history_dialog")

        # Refresh bubbles
        self.history_panel.set_history(conversation_history)
        # Switch layout to "history view"
        self._enter_history_mode()

    @QtCore.pyqtSlot()
    def show_applications_overlay(self):
        """
        Show the embedded applications overlay inside the main window.
        Similar to the history overlay, it covers the whole content area.
        """
        self.logger.debug("show_applications_overlay")

        # If the sidebar is open, close it so the face is fully visible behind.
        if getattr(self, "_sidebarOpen", False):
            self.toggleSidebar(force_close=True)

        self._apps_mode_active = True

        # While the apps overlay is open, hide floating mic / user-bottom controls
        self.immersive_mic_button.hide()
        self.immersive_cancel_button.hide()
        self.user_input_container.hide()
        self.user_wake_button.hide()
        self.immersive_sing_button.hide()
        self._layout_overlays()


    @QtCore.pyqtSlot()
    def hide_applications_overlay(self):
        """
        Hide the applications overlay and restore normal UI controls.
        """
        if not self._apps_mode_active:
            return

        self.logger.debug("hide_applications_overlay")
        self._apps_mode_active = False
        self.apps_panel.hide()

        if self._immersive_mode:
            self.immersive_mic_button.show()
            if self._is_sleeping:
                self.user_wake_button.show()
            else:
                self.user_input_container.show()
            # Restore sing button in user mode
            self.immersive_sing_button.show()

        self._layout_overlays()


    def _enter_history_mode(self):
        """
        Internal helper: swap the main UI into 'history page' mode.

        - Face stays visible so expressions show behind the overlay.
        - Camera preview and application container are hidden.
        - History panel is shown as a full overlay over the content area.
        - In Developer mode, the shared ChatArea is moved to the bottom of
          the history panel; in User (immersive) mode, the floating input
          bar + mic button are used instead.
        """
        if self._history_mode_active:
            # Already in history mode; just ensure panel is visible and laid out.
            self.history_panel.show()
            self.history_panel.raise_()
            self._layout_overlays()
            return

        self.logger.debug("_enter_history_mode")
        self._history_mode_active = True

        # If the sidebar is open, close it so the full face is visible behind
        # the history overlay.
        if getattr(self, "_sidebarOpen", False):
            self.toggleSidebar(force_close=True)

        # Show main face behind the overlay; hide other big visual widgets.
        self.face.show()
        self.camera_preview.hide()
        self.application_container.hide()

        # Developer mode: move ChatArea into the history panel footer so it
        # behaves like a messenger-style window.
        # User (immersive) mode: footer left empty; input comes from the
        # floating user-mode bar + big mic button.
        if not self._immersive_mode:
            self.chat.setParent(self.history_panel.footer_container)
            self.history_panel.set_footer_widget(self.chat)
            self.chat.show()
        else:
            # Ensure no dev ChatArea appears at the bottom in User mode
            self.history_panel.set_footer_widget(None)
            self.chat.hide()

        # Show history panel; geometry and z-order are handled in _layout_overlays
        self.history_panel.show()

        self._layout_overlays()

    @QtCore.pyqtSlot()
    def play_isolution_video(self):
        """
        Backwards-compatible helper: plays isolution.mp4 in silent mode.
        Not used by the new System window, but kept in case other code calls it.
        """
        from pathlib import Path
        default_path = RES_DIR / "isolution.mp4"
        self.play_video_silent(str(default_path))
    def play_video_silent(self, video_path: str):
        """
        Plays a given .mp4 in a full-screen QLabel over the whole window
        with NO sound. Can be closed by pressing 'Q' in this window.
        """

        # Only in Developer mode
        if not settings.DEVELOPER_MODE:
            self.logger.info("Silent video requested in User mode; ignoring.")
            return

        if self._video_mode_active:
            self.logger.debug("A silent video is already playing.")
            return

        if not os.path.exists(video_path):
            self.logger.error(f"Video not found at: {video_path}")
            QtWidgets.QToolTip.showText(
                self.mapToGlobal(QtCore.QPoint(20, 60)),
                f"Video not found: {video_path}",
                self,
            )
            return

        self.logger.info(f"Starting silent video playback: {video_path}")
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            self.logger.error("Failed to open video with OpenCV.")
            QtWidgets.QToolTip.showText(
                self.mapToGlobal(QtCore.QPoint(20, 60)),
                f"Failed to open video: {video_path}",
                self,
            )
            return

        self._video_capture = cap
        self._video_mode_active = True

        # Remember whether we were fullscreen already, then force fullscreen
        self._was_fullscreen_before_video = self.isFullScreen()
        if not self._was_fullscreen_before_video:
            self.showFullScreen()

        # Close sidebar / overlays for clean full-screen content
        if getattr(self, "_sidebarOpen", False):
            self.toggleSidebar(force_close=True)
        self._history_mode_active = False
        if hasattr(self, "history_panel"):
            self.history_panel.hide()
        self._apps_mode_active = False
        if hasattr(self, "apps_panel"):
            self.apps_panel.hide()
        self.scrim.hide()

        # Hide normal UI elements (including top status bar)
        self.statusBarThin.hide()
        self.face.hide()
        self.chat.hide()
        self.camera_preview.hide()
        self.application_container.hide()
        self.game_close_button.hide()
        self.immersive_sidebar_button.hide()
        self.immersive_mic_button.hide()
        self.immersive_cancel_button.hide()
        self.user_input_container.hide()
        self.user_wake_button.hide()
        self.immersive_sing_button.hide()

        # Make a label that covers the ENTIRE window for full-screen video
        if self.video_label is None:
            self.video_label = QtWidgets.QLabel(self)
            self.video_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            self.video_label.setStyleSheet("background-color: black;")

        self.video_label.setGeometry(0, 0, self.width(), self.height())
        self.video_label.show()
        self.video_label.raise_()

        # Timer to pump frames from OpenCV to the QLabel
        if self.video_timer is None:
            self.video_timer = QtCore.QTimer(self)
            self.video_timer.timeout.connect(self._update_video_frame)

        self.video_timer.start(30)  # ~30 fps
    def play_video_with_sound(self, video_path: str):
        """
        Plays a given .mp4 with sound using an external player (e.g. mpv) in fullscreen.
        The external player window handles 'q' to quit.
        """

        if not settings.DEVELOPER_MODE:
            self.logger.info("Video-with-sound requested in User mode; ignoring.")
            return

        if not os.path.exists(video_path):
            self.logger.error(f"Video not found at: {video_path}")
            QtWidgets.QToolTip.showText(
                self.mapToGlobal(QtCore.QPoint(20, 60)),
                f"Video not found: {video_path}",
                self,
            )
            return

        # If a previous external player is still running, try to stop it
        if hasattr(self, "_external_video_process") and self._external_video_process is not None:
            try:
                self._external_video_process.terminate()
            except Exception:
                pass
            self._external_video_process = None

        try:
            # mpv: --fs for fullscreen; 'q' key exits mpv itself.
            self._external_video_process = subprocess.Popen(
                ["mpv", "--fs", "--quiet", video_path]
            )
            self.logger.info(f"Started external video player for: {video_path}")
        except FileNotFoundError:
            self.logger.error("mpv not found on system PATH.")
            QtWidgets.QToolTip.showText(
                self.mapToGlobal(QtCore.QPoint(20, 60)),
                "Error: 'mpv' not found. Please install mpv or adjust the player command.",
                self,
            )
        except Exception as e:
            self.logger.error(f"Failed to launch external video player: {e}")
            QtWidgets.QToolTip.showText(
                self.mapToGlobal(QtCore.QPoint(20, 60)),
                f"Failed to play video with sound: {e}",
                self,
            )
    def start_bgm(self, audio_path: str):
        """
        Start looping background music from a .mp3 file.
        Used by the System window's 'Play BGM' button.
        """
        if not HAS_PYGAME:
            QtWidgets.QToolTip.showText(
                self.mapToGlobal(QtCore.QPoint(20, 60)),
                "pygame is not installed; cannot play BGM.",
                self,
            )
            self._bgm_playing = False
            return

        if not os.path.exists(audio_path):
            QtWidgets.QToolTip.showText(
                self.mapToGlobal(QtCore.QPoint(20, 60)),
                f"BGM file not found: {audio_path}",
                self,
            )
            self._bgm_playing = False
            return

        try:
            if pygame.mixer.get_init() is None:
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
        except Exception:
            try:
                pygame.mixer.init()
            except Exception as e:
                self.logger.error(f"Failed to init pygame mixer for BGM: {e}")
                QtWidgets.QToolTip.showText(
                    self.mapToGlobal(QtCore.QPoint(20, 60)),
                    "Failed to initialise audio backend for BGM.",
                    self,
                )
                self._bgm_playing = False
                return

        try:
            pygame.mixer.music.load(audio_path)
            pygame.mixer.music.set_volume(0.4)
            pygame.mixer.music.play(-1)  # loop forever
            self._bgm_playing = True
            self.logger.info(f"BGM started: {audio_path}")
        except Exception as e:
            self.logger.error(f"Failed to start BGM: {e}")
            QtWidgets.QToolTip.showText(
                self.mapToGlobal(QtCore.QPoint(20, 60)),
                f"Failed to play BGM: {e}",
                self,
            )
            self._bgm_playing = False

    def stop_bgm(self):
        """
        Stop global background music if it's playing.
        """
        if not HAS_PYGAME:
            self._bgm_playing = False
            return

        try:
            if pygame.mixer.get_init() is not None:
                pygame.mixer.music.stop()
        except Exception as e:
            self.logger.error(f"Error stopping BGM: {e}")

        self._bgm_playing = False
        self.logger.info("BGM stopped.")
    @QtCore.pyqtSlot()
    def show_system_window(self):
        """
        Show the System window (Developer mode only) with:
          - Play Video        (with sound, external player)
          - Play Video (no sound)  (inside this window, OpenCV, 'Q' to quit)
          - Play / Stop BGM   (global background music)
        """
        if not settings.DEVELOPER_MODE:
            self.logger.info("System window requested in User mode; ignoring.")
            return

        if self._system_dialog is None:
            dlg = QtWidgets.QDialog(self)
            dlg.setWindowTitle("System")
            dlg.setModal(False)
            dlg.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose, False)

            layout = QtWidgets.QVBoxLayout(dlg)
            layout.setContentsMargins(20, 20, 20, 20)
            layout.setSpacing(12)

            # Buttons
            btn_play_video = QtWidgets.QPushButton("Play Video", dlg)
            btn_play_video_no_sound = QtWidgets.QPushButton("Play Video (No Sound)", dlg)
            btn_bgm = QtWidgets.QPushButton("Play BGM", dlg)

            btn_play_video.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor))
            btn_play_video_no_sound.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor))
            btn_bgm.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor))

            btn_play_video.clicked.connect(self._system_play_video_with_sound)
            btn_play_video_no_sound.clicked.connect(self._system_play_video_silent)
            btn_bgm.clicked.connect(self._system_toggle_bgm)

            layout.addWidget(btn_play_video)
            layout.addWidget(btn_play_video_no_sound)
            layout.addWidget(btn_bgm)
            layout.addStretch(1)

            self._system_dialog = dlg
            self._system_bgm_button = btn_bgm

        # Sync BGM button text with current state
        if self._system_bgm_button is not None:
            self._system_bgm_button.setText("Stop BGM" if self._bgm_playing else "Play BGM")

        self._system_dialog.show()
        self._system_dialog.raise_()
        self._system_dialog.activateWindow()


        
    def _system_play_video_with_sound(self):
        """
        Slot for System window 'Play Video' button.
        Lets the user pick a .mp4 from RES_DIR and plays it with sound.
        """
        start_dir = str(RES_DIR)
        file_path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self,
            "Select video (with sound)",
            start_dir,
            "Video Files (*.mp4)"
        )
        if file_path:
            self.play_video_with_sound(file_path)

    def _system_play_video_silent(self):
        """
        Slot for System window 'Play Video (No Sound)' button.
        Lets the user pick a .mp4 from RES_DIR and plays it silently
        in full-screen inside this window (Q to quit).
        """
        start_dir = str(RES_DIR)
        file_path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self,
            "Select video (no sound)",
            start_dir,
            "Video Files (*.mp4)"
        )
        if file_path:
            self.play_video_silent(file_path)

    def _system_toggle_bgm(self):
        """
        Slot for System window BGM button.
        If no BGM is playing: ask user to pick .mp3 and start it.
        If BGM is playing: stop it.
        """
        if not self._bgm_playing:
            start_dir = str(RES_DIR)
            file_path, _ = QtWidgets.QFileDialog.getOpenFileName(
                self,
                "Select BGM (.mp3)",
                start_dir,
                "Audio Files (*.mp3)"
            )
            if file_path:
                self.start_bgm(file_path)
        else:
            self.stop_bgm()

        # Update button text if the dialog is open
        if self._system_bgm_button is not None:
            self._system_bgm_button.setText("Stop BGM" if self._bgm_playing else "Play BGM")

    def _update_video_frame(self):
        """
        Grabs the next frame from the video and displays it scaled to the full window.
        """
        if not self._video_mode_active or self._video_capture is None:
            return

        ret, frame = self._video_capture.read()
        if not ret:
            # End of video; stop automatically
            self.logger.info("Video finished; stopping playback.")
            self.stop_video_playback()
            return

        # Convert BGR (OpenCV) -> QImage
        h, w = frame.shape[:2]
        bytes_per_line = 3 * w
        qt_image = QtGui.QImage(
            frame.data, w, h, bytes_per_line, QtGui.QImage.Format.Format_BGR888
        )
        pixmap = QtGui.QPixmap.fromImage(qt_image)

        # Scale to fill the WHOLE window while keeping aspect ratio
        target_size = self.size()
        if not target_size.isValid() or target_size.width() == 0 or target_size.height() == 0:
            target_size = self.size()

        scaled = pixmap.scaled(
            target_size,
            QtCore.Qt.AspectRatioMode.KeepAspectRatio,
            QtCore.Qt.TransformationMode.SmoothTransformation,
        )
        if self.video_label is not None:
            self.video_label.setPixmap(scaled)

    def stop_video_playback(self):
        """
        Stops video playback and restores the normal UI.
        """
        if not self._video_mode_active:
            return

        self.logger.info("Stopping video playback.")
        self._video_mode_active = False

        # Stop timer
        if self.video_timer is not None:
            self.video_timer.stop()

        # Release video capture
        if self._video_capture is not None:
            try:
                self._video_capture.release()
            except Exception as e:
                self.logger.error(f"Error releasing video capture: {e}")
            self._video_capture = None

        # Hide video label
        if self.video_label is not None:
            self.video_label.hide()
            self.video_label.clear()

        # If we forced fullscreen for the video, go back to normal
        if not self._was_fullscreen_before_video and self.isFullScreen():
            self.showNormal()

        # Restore base UI depending on mode
        self.face.show()

        if self._immersive_mode:
            # User mode: chat hidden, big mic + bottom controls
            self.chat.hide()
            self.statusBarThin.hide()
            self.immersive_mic_button.show()
            if self._is_sleeping:
                self.user_wake_button.show()
            else:
                self.user_input_container.show()
            if not self._sidebarOpen:
                self.immersive_sidebar_button.show()
        else:
            # Developer mode: show status bar + chat, no immersive controls
            self.statusBarThin.show()
            self.chat.show()
            self.immersive_mic_button.hide()
            self.immersive_sidebar_button.hide()
            self.user_input_container.hide()
            self.user_wake_button.hide()
            self.immersive_sing_button.hide()

        # No game / app UI resumed; those are handled separately
        self.application_container.hide()
        self._layout_overlays()

    @QtCore.pyqtSlot()
    def hide_history_panel(self):
        """
        Leave the conversation history and return to the normal main UI.
        """
        if not self._history_mode_active:
            return

        self.logger.debug("hide_history_panel")
        self._history_mode_active = False

        # Hide the history panel
        self.history_panel.hide()

        # Move ChatArea back to the main content layout at the bottom
        if not self._immersive_mode:
            self.chat.setParent(self.content)
            # Ensure chat is last in the content layout (below face/camera)
            self.contentLayout.addWidget(self.chat, 0)

        # Restore main visual widgets
        self.face.show()
        self.camera_preview.hide()
        self.application_container.hide()

        # Restore bottom bar according to mode
        if self._immersive_mode:
            # User mode: chat bar hidden, big mic + user bottom bar visible
            self.chat.hide()
            self.immersive_mic_button.show()
        else:
            # Developer mode: chat bar visible, no big mic
            self.chat.show()
            self.immersive_mic_button.hide()


        self._layout_overlays()

    def _handle_history_clear(self):
        """
        Internal helper to route 'Clear Memory' from the history panel
        to the existing clear-memory pipeline (hidden button).
        """
        self.logger.debug("_handle_history_clear")
        # Reuse the existing clear-memory wiring
        self.clear_memory_button.click()


    
    def get_current_expression(self) -> Expression:
        """
        Returns the current expression of the bot's UI.
        """

        return self.face.currentExpression

