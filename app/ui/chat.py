from app.system.settings import RES_DIR, INTRO_TEXT
from PyQt6 import QtCore, QtGui, QtWidgets
import os


class ChatArea(QtWidgets.QWidget):
    sendTyped = QtCore.pyqtSignal(str)
    micStart = QtCore.pyqtSignal()
    micConfirm = QtCore.pyqtSignal()
    micCancel = QtCore.pyqtSignal()
    wakePressed = QtCore.pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ChatArea")
        self.setStyleSheet("""
            #ChatArea { background-color: rgba(0, 0, 0, 0.5); border-top: 1px solid #222; } 
            QLineEdit { color: #e6e6e6; background: #111214; border: 1px solid #333; border-radius: 10px; padding: 10px 12px; } 
            QPushButton#IconButton { background: #101011; border-radius: 10px; padding: 8px 12px; min-width: 44px; min-height: 36px; } 
            QPushButton#IconButton:hover { background: #161616; } 
            QPushButton#WakeButton { background: #111827; border-radius: 12px; padding: 14px; color: #e6e6e6; font-weight: 600; } 
            QPushButton#WakeButton:hover { background: #212122; }
        """)


        # --- Load mic icon (same dir as this file) ---
        self._mic_icon = None
        
        mic_icon_path = RES_DIR / "mic_studio.png"

        if mic_icon_path.exists():
            self._mic_icon = QtGui.QIcon(str(mic_icon_path))

        self.v = QtWidgets.QVBoxLayout(self)
        self.v.setContentsMargins(12, 8, 12, 12)
        self.v.setSpacing(6)

        # Robot chat bubble at top of area
        self.robotBubble = ChatBubble(INTRO_TEXT, is_robot=True)
        self.v.addWidget(self.robotBubble)
        self.robotBubble.hide()
        # Spacer
        self.v.addStretch(1)

        # --- Awake row wrapped in its own container so we can hide/show it ---
        self.awakeContainer = QtWidgets.QWidget(self)
        self.awakeContainer.setObjectName("AwakeContainer")
        self.awakeRow = QtWidgets.QHBoxLayout(self.awakeContainer)
        self.awakeRow.setSpacing(8)
        self.awakeRow.setContentsMargins(0, 0, 0, 0)

        # Text input field
        self.inputLine = QtWidgets.QLineEdit()
        self.inputLine.setPlaceholderText("Type your question…")
        self.inputLine.returnPressed.connect(self._onSend)
        
        # Mic button (normal mode) now uses PNG icon instead of emoji
        self.micBtn = QtWidgets.QPushButton()
        self.micBtn.setObjectName("IconButton")
        self.micBtn.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor))
        self.micBtn.clicked.connect(self.micStart.emit)
        self.micBtn.setToolTip("Start voice command")
        if self._mic_icon is not None:
            self.micBtn.setIcon(self._mic_icon)
            self.micBtn.setIconSize(QtCore.QSize(20, 20))
        else:
            self.micBtn.setText("🎤")

        # Send button
        self.sendBtn = QtWidgets.QPushButton("➤")
        self.sendBtn.setObjectName("IconButton")
        self.sendBtn.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor))
        self.sendBtn.clicked.connect(self._onSend)
        self.sendBtn.setToolTip("Send typed text")

        # Buttons for voice mode (confirm/cancel)
        self.crossBtn = QtWidgets.QPushButton("✗")
        self.crossBtn.setObjectName("IconButton")
        self.crossBtn.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor))
        self.crossBtn.hide()
        self.crossBtn.clicked.connect(self.micCancel.emit)
        self.crossBtn.setToolTip("Cancel voice command")

        self.tickBtn = QtWidgets.QPushButton("✓")
        self.tickBtn.setObjectName("IconButton")
        self.tickBtn.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor))
        self.tickBtn.hide()
        self.tickBtn.clicked.connect(self.micConfirm.emit)
        self.tickBtn.setToolTip("Finish and process voice command")
        
        # Add widgets to the input row
        self.awakeRow.addWidget(self.inputLine, 1)
        self.awakeRow.addWidget(self.micBtn, 0)
        self.awakeRow.addWidget(self.sendBtn, 0)
        self.awakeRow.addWidget(self.crossBtn, 0)
        self.awakeRow.addWidget(self.tickBtn, 0)

        # Add awake container to main layout
        self.v.addWidget(self.awakeContainer)

        # "Wake up" button for sleep mode (starts hidden, replaces chat row when shown)
        self.wakeBtn = QtWidgets.QPushButton("Tap to wake BeepBoop")
        self.wakeBtn.setObjectName("WakeButton")
        self.wakeBtn.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor))
        self.wakeBtn.clicked.connect(self.wakePressed.emit)
        self.v.addWidget(self.wakeBtn)
        self.wakeBtn.hide()

    # ------------- Public API -----------------

    def setRobotText(self, text: str):
        self.robotBubble.setText(text)

    def enterVoiceMode(self):
        """
        Called when STT listening starts: hide send/mic, show ✓ and ✗.
        """
        self.micBtn.hide()
        self.sendBtn.hide()
        self.crossBtn.show()
        self.tickBtn.show()

    def exitVoiceMode(self):
        """
        Called when STT listening ends/cancels: restore mic + send, hide ✓ and ✗.
        """
        self.crossBtn.hide()
        self.tickBtn.hide()
        self.micBtn.show()
        self.sendBtn.show()

    def setSleepingUI(self, sleeping: bool):
        """
        Called when robot goes to sleep / wakes up.
        In sleep mode:
          - hide the entire chat input row (awakeContainer)
          - show only the Wake button under the bubble
        """
        if sleeping:
            # Disable and hide input row
            self.inputLine.clear()
            self.awakeContainer.hide()
            self.wakeBtn.show()
            self.exitVoiceMode()
            self.robotBubble.setText("Beepboop is sleeping")
        else:
            # Restore normal chat row
            self.awakeContainer.show()
            self.wakeBtn.hide()
            self.exitVoiceMode()
            self.inputLine.setEnabled(True)
            self.micBtn.setEnabled(True)
            self.sendBtn.setEnabled(True)
            self.robotBubble.setText(INTRO_TEXT)



    # ------------- Internal helpers -----------------

    def _onSend(self):
        text = self.inputLine.text().strip()
        if not text:
            return
        self.inputLine.clear()
        self.sendTyped.emit(text)

    def setScale(self, scale: float) -> None:
        """
        Scale fonts and padding for the chat footer + intro bubble.
        """
        # Adjust outer margins a bit
        self.v.setContentsMargins(12, int(8 * scale), 12, int(12 * scale))

        # Robot intro bubble
        if hasattr(self, "robotBubble") and self.robotBubble is not None:
            if hasattr(self.robotBubble, "setScale"):
                self.robotBubble.setScale(scale)

        # Input line + buttons
        font_line = self.inputLine.font()
        font_line.setPointSizeF(14 * scale)
        self.inputLine.setFont(font_line)

        # Icon buttons (mic, send, cross, tick)
        btn_font_px = int(14 * scale)
        icon_min_w = int(44 * scale)
        icon_min_h = int(36 * scale)
        for btn in (self.micBtn, self.sendBtn, self.crossBtn, self.tickBtn):
            f = btn.font()
            f.setPointSizeF(btn_font_px)
            btn.setFont(f)
            btn.setMinimumSize(icon_min_w, icon_min_h)

        # Mic icon size
        if self._mic_icon is not None:
            self.micBtn.setIconSize(QtCore.QSize(int(20 * scale), int(20 * scale)))

        # Wake button font
        wake_font = self.wakeBtn.font()
        wake_font.setPointSizeF(15 * scale)
        self.wakeBtn.setFont(wake_font)



class ChatBubble(QtWidgets.QLabel):
    def __init__(self, text="", is_robot=True, parent=None):
        super().__init__(text, parent)
        self._base_font_size = 28
        self._is_robot = is_robot
        self.setWordWrap(True)
    
        self._apply_style(scale=1.0)

    def _apply_style(self, scale: float) -> None:
        font_px = int(self._base_font_size * scale)
        self.setStyleSheet(
            f"QLabel {{ background: {'#1f2937' if self._is_robot else '#111827'}; "
            f"color: {'#e5e7eb' if self._is_robot else '#e5e7eb'}; "
            f"border: 1px solid #334155; border-radius: 10px; padding: 10px; "
            f"font-size: {font_px}px; font-family: 'Poppins', 'Segoe UI', 'Sans-Serif'; }}"
        )

    def setScale(self, scale: float) -> None:
        self._apply_style(scale)

class AudioVisualizer(QtWidgets.QWidget):
    """
    Audio-driven visualizer for User mode.
    - Displays a thin row of vertical bars centred on a horizontal line.
    - Height is controlled by a single scalar level in [0, 1] from mic input.
    """

    def __init__(self, parent=None, bar_count: int = 48):
        super().__init__(parent)
        self._bar_count = bar_count
        self._levels = [0.0] * self._bar_count  # per-bar instantaneous levels
        self._level = 0.0          # latest raw mic level [0..1]
        self._smoothed_level = 0.0 # smoothed version for smoother animation

        self._timer = QtCore.QTimer(self)
        self._timer.timeout.connect(self._tick)

        # Thinner bar line
        self.setMinimumHeight(32)
        self.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Expanding,
            QtWidgets.QSizePolicy.Policy.Fixed
        )
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground, True)

    # ---- External API ------------------------------------------------------

    def start_animation(self, interval_ms: int = 40) -> None:
        """Start Qt timer (visualizer will follow mic levels)."""
        if not self._timer.isActive():
            self._timer.start(interval_ms)

    def stop_animation(self) -> None:
        """Stop timer and fade bars out."""
        if self._timer.isActive():
            self._timer.stop()
        self._level = 0.0
        self._smoothed_level = 0.0
        self._levels = [0.0] * self._bar_count
        self.update()

    def set_level(self, level: float) -> None:
        """
        Set current mic loudness in [0, 1].
        Call this from audio code (we'll connect it in MainWindow).
        """
        try:
            lvl = float(level)
        except (TypeError, ValueError):
            return
        self._level = max(0.0, min(1.0, lvl))

    # Backwards-compatible helper if you ever call set_levels(list)
    def set_levels(self, levels) -> None:
        if not levels:
            return
        try:
            mx = max(float(v) for v in levels)
        except Exception:
            return
        self.set_level(mx)

    # ---- Internals ---------------------------------------------------------

    def _tick(self):
        """
        Smooth the incoming level and distribute it across bars so that
        the centre bars are tallest and edges are smallest.
        """
        # Smooth transitions
        alpha = 0.3
        self._smoothed_level += (self._level - self._smoothed_level) * alpha
        base = self._smoothed_level

        count = self._bar_count
        centre = (count - 1) / 2.0
        new_levels = []

        for i in range(count):
            # Distance from centre -> falloff factor
            d = abs(i - centre)
            falloff = max(0.0, 1.0 - d / (count / 2.0))  # 1 at centre, 0 at edges
            v = base * falloff
            new_levels.append(v)

        self._levels = new_levels
        self.update()

    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        if not self._levels:
            return

        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)

        w = self.width()
        h = self.height()

        bar_color = QtGui.QColor(241, 245, 249)  # light neutral
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(bar_color)

        count = self._bar_count
        # Thin bars with small gaps
        total_gap = count  # 1 px gap between bars
        bar_width = max(1, (w - total_gap) // count)

        mid_y = h / 2.0
        max_half = h * 0.22  # keep the line quite thin

        for i, level in enumerate(self._levels):
            half_h = level * max_half
            x = i * (bar_width + 1)
            top = mid_y - half_h
            bar_h = max(2.0, half_h * 2.0)

            rect = QtCore.QRectF(x, top, bar_width, bar_h)
            painter.drawRoundedRect(rect, bar_width / 2.0, bar_width / 2.0)
