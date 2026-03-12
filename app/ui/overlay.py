from PyQt6 import QtCore, QtGui, QtWidgets
from app.system.settings import RECORDING_ACTIVE, DEVELOPER_MODE


class OnOffToggle(QtWidgets.QWidget):
    """
    A custom toggle switch for Developer / User mode.

    - unchecked  -> Developer
    - checked    -> User (immersive / fullscreen)
    """

    toggled = QtCore.pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._checked = not DEVELOPER_MODE
        self._scale = 1.0
        self.setFixedSize(120, 32)
        self.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor))

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, checked: bool) -> None:
        checked = bool(checked)
        if self._checked == checked:
            return
        self._checked = checked
        self.update()
        self.toggled.emit(self._checked)

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        # Toggle the state when the user clicks the switch
        self.setChecked(not self._checked)
        super().mousePressEvent(event)

    def setScale(self, scale: float) -> None:
        """
        Resize the pill and text for different window sizes.
        """
        self._scale = float(scale) if scale > 0 else 1.0
        w = int(120 * self._scale)
        h = int(32 * self._scale)
        self.setFixedSize(w, h)
        self.update()


    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        radius = self.height() / 2 - 1
        margin = 2
        track_rect = QtCore.QRectF(
            margin,
            margin,
            self.width() - 2 * margin,
            self.height() - 2 * margin,
        )

        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)

        # Track colour
        if self._checked:
            # User mode (immersive)
            track_color = QtGui.QColor(168, 85, 247)  # purple
        else:
            # Developer mode (non-immersive)
            track_color = QtGui.QColor(70, 70, 80)
        painter.setBrush(track_color)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.drawRoundedRect(track_rect, radius, radius)

        # Text inside the pill
        painter.setPen(QtGui.QColor(245, 245, 255))
        font = painter.font()
        base_pt = 10
        font.setPointSizeF(base_pt * self._scale)
        painter.setFont(font)


        thumb_radius = radius - 1

        if self._checked:
            # User mode: dot on the right, text on the left side
            text = "User"
            text_rect = track_rect.adjusted(8, 0, -(thumb_radius * 2 + 6), 0)
            align = (
                QtCore.Qt.AlignmentFlag.AlignVCenter
                | QtCore.Qt.AlignmentFlag.AlignLeft
            )
        else:
            # Developer mode: dot on the left, text on the right side
            text = "Developer"
            text_rect = track_rect.adjusted(thumb_radius * 2 + 6, 0, -8, 0)
            align = (
                QtCore.Qt.AlignmentFlag.AlignVCenter
                | QtCore.Qt.AlignmentFlag.AlignRight
            )

        painter.drawText(text_rect, int(align), text)

        # Thumb (dot)
        if self._checked:
            cx = track_rect.right() - thumb_radius
        else:
            cx = track_rect.left() + thumb_radius
        cy = track_rect.center().y()

        thumb_center = QtCore.QPointF(cx, cy)
        painter.setBrush(QtGui.QColor(245, 245, 255))
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.drawEllipse(thumb_center, thumb_radius, thumb_radius)



class SidebarOverlay(QtWidgets.QFrame):
    """
    Slide-out sidebar with controls. Signals are connected by MainWindow.
    """

    restartApplication = QtCore.pyqtSignal()
    toggleImmersiveMode = QtCore.pyqtSignal()
    toggleFullScreen = QtCore.pyqtSignal()
    showConversationHistory = QtCore.pyqtSignal()
    showApplicationWindow = QtCore.pyqtSignal()
    # Signals for study data recording, triggered by investigator controls.
    startRecording = QtCore.pyqtSignal()
    stopRecording = QtCore.pyqtSignal()

    # NEW: request to open System window
    openSystemRequested = QtCore.pyqtSignal()


    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("SidebarOverlay")
        self.setStyleSheet(
            "#SidebarOverlay {"
            "  background-color: #111318;"
            "  border-right: 1px solid #252835;"
            "}"
            "#SidebarOverlay QPushButton {"
            "  text-align: left;"
            "  padding: 10px 14px;"
            "  margin: 4px 8px;"
            "  border-radius: 10px;"
            "  border: none;"
            "  color: #e5e7ff;"
            "  background-color: #1c1f2a;"
            "  font-size: 14px;"
            "}"
            "#SidebarOverlay QPushButton:hover {"
            "  background-color: #262a39;"
            "}"
        )

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(10, 12, 10, 12)
        layout.setSpacing(8)

        # --- Immersive (fullscreen) toggle at the very top ---
        mode_row = QtWidgets.QHBoxLayout()
        mode_row.setSpacing(10)

        # Developer/User mode toggle (text inside the pill)
        self.immersive_toggle = OnOffToggle(self)
        self.immersive_toggle.toggled.connect(self._on_immersive_toggled)

        mode_row.addWidget(self.immersive_toggle)
        mode_row.addStretch(1)
        layout.addLayout(mode_row)
        self.recordingActive = RECORDING_ACTIVE

        # Divider
        divider = QtWidgets.QFrame(self)
        divider.setFrameShape(QtWidgets.QFrame.Shape.HLine)
        divider.setFrameShadow(QtWidgets.QFrame.Shadow.Sunken)
        divider.setStyleSheet("color: #252835;")
        layout.addWidget(divider)

        # --- Other sidebar buttons underneath ---
        self.history_button = QtWidgets.QPushButton("Chat History", self)
        self.history_button.setObjectName("HistoryButton")
        self.history_button.setCursor(
            QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        )
        self.history_button.clicked.connect(self.showConversationHistory.emit)

        self.apps_button = QtWidgets.QPushButton("Applications window", self)
        self.apps_button.setObjectName("AppsButton")
        self.apps_button.setCursor(
            QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        )
        self.apps_button.clicked.connect(self.showApplicationWindow.emit)
        # NEW: System button (Developer mode only)
        self.system_button = QtWidgets.QPushButton("System", self)
        self.system_button.setObjectName("SystemButton")
        self.startRecording.emit()
        self.system_button.setCursor(
            QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        )
        self.system_button.clicked.connect(self.openSystemRequested.emit)


        # --- Investigator controls for study data recording (toggle button) ---
        if self.recordingActive:
            self.recording_toggle_button = QtWidgets.QPushButton("Stop Recording", self)
        else:
            self.recording_toggle_button = QtWidgets.QPushButton("Start Recording", self)
        self.recording_toggle_button.setObjectName("RecordingToggleButton")
        self.recording_toggle_button.setCursor(
            QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        )
        self.recording_toggle_button.clicked.connect(self._on_recording_toggled)
        # --- End of investigator controls ---

        self.fullscreen_button = QtWidgets.QPushButton("Enter / exit fullscreen", self)
        self.fullscreen_button.setObjectName("FullscreenButton")
        self.fullscreen_button.setCursor(
            QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        )
        self.fullscreen_button.clicked.connect(self.toggleFullScreen.emit)

        self.restart_button = QtWidgets.QPushButton("Restart application", self)
        self.restart_button.setObjectName("RestartButton")
        self.restart_button.setCursor(
            QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        )
        self.restart_button.clicked.connect(self.restartApplication.emit)

        layout.addWidget(self.history_button)
        layout.addWidget(self.apps_button)
        layout.addWidget(self.system_button)
        layout.addWidget(self.recording_toggle_button)
        layout.addWidget(self.fullscreen_button)
        layout.addWidget(self.restart_button)

        # Backwards-compatibility attribute names
        self.btn_restart_app = self.restart_button
        self.btn_fullscreen = self.fullscreen_button
        self.btn_history = self.history_button
        self.btn_applications = self.apps_button
        self.btn_start_recording = self.recording_toggle_button
        self.btn_stop_recording = self.recording_toggle_button

        # Old code refers to sidebar.btn_immersive.setText(...)
        self.btn_immersive = QtWidgets.QPushButton(self)
        self.btn_immersive.hide()

        layout.addStretch(1)

    @QtCore.pyqtSlot()
    def _on_recording_toggled(self) -> None:
        self.recordingActive = not self.recordingActive
        if self.recordingActive:
            self.recording_toggle_button.setText("Stop Recording")
            self.startRecording.emit()
        else:
            self.recording_toggle_button.setText("Start Recording")
            self.stopRecording.emit()

    def _on_immersive_toggled(self, checked: bool) -> None:
        # Keep same signature as existing MainWindow.toggle_immersive_mode
        self.toggleImmersiveMode.emit()

    def setImmersiveChecked(self, checked: bool) -> None:
        """
        Helper for MainWindow to sync visual state of the toggle.

        In this UI:
          - unchecked (False) -> Developer mode (non-immersive)
          - checked   (True)  -> User mode (immersive)
        """
        is_user_mode = bool(checked)

        was_blocked = self.immersive_toggle.blockSignals(True)
        self.immersive_toggle.setChecked(is_user_mode)
        self.immersive_toggle.blockSignals(was_blocked)

        # Update the pill toggle itself
        self.immersive_toggle.setChecked(is_user_mode)

        # Developer-only controls are hidden when in User mode to provide a
        # clean interface for study participants.
        self.fullscreen_button.setVisible(not is_user_mode)
        self.restart_button.setVisible(not is_user_mode)
        self.recording_toggle_button.setVisible(not is_user_mode)
        # NEW: System is also dev-only
        if hasattr(self, "system_button"):
            self.system_button.setVisible(not is_user_mode)


    def setScale(self, scale: float) -> None:
        """
        Scale sidebar button fonts and the Dev/User toggle.
        """
        font_px = int(14 * scale)
        self.setStyleSheet(
            f"#SidebarOverlay {{"
            f"  background-color: #111318;"
            f"  border-right: 1px solid #252835;"
            f"}}"
            f"#SidebarOverlay QPushButton {{"
            f"  text-align: left;"
            f"  padding: 10px 14px;"
            f"  margin: 4px 8px;"
            f"  border-radius: 10px;"
            f"  border: none;"
            f"  color: #e5e7ff;"
            f"  background-color: #1c1f2a;"
            f"  font-size: {font_px}px;"
            f"}}"
            f"#SidebarOverlay QPushButton:hover {{"
            f"  background-color: #262a39;"
            f"}}"
        )

        # Dev/User toggle pill
        if hasattr(self, "immersive_toggle") and self.immersive_toggle is not None:
            self.immersive_toggle.setScale(scale)


class StatusBarThin(QtWidgets.QFrame):
    """
    Thin top bar with a hamburger button and current expression label.
    """

    toggleSidebarRequested = QtCore.pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("StatusBarThin")
        self.setFixedHeight(40)

        self.setStyleSheet(
            "#StatusBarThin {"
            "  background-color: #090a0f;"
            "  border-bottom: 1px solid #252835;"
            "}"
            "QPushButton#Hamburger {"
            "  background: transparent;"
            "  color: #f9fafb;"
            "  border: none;"
            "  font-size: 18px;"
            "}"
            "QPushButton#Hamburger:hover {"
            "  color: #a5b4fc;"
            "}"
            "QLabel#ExpressionLabel {"
            "  color: #e5e7ff;"
            "  font-size: 13px;"
            "  font-weight: 600;"
            "}"
        )

        h = QtWidgets.QHBoxLayout(self)
        h.setContentsMargins(6, 0, 6, 0)
        h.setSpacing(0)

        self.hamburger = QtWidgets.QPushButton("≡", self)
        self.hamburger.setObjectName("Hamburger")
        self.hamburger.setCursor(
            QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        )
        self.hamburger.clicked.connect(self.toggleSidebarRequested.emit)

        self.exprLabel = QtWidgets.QLabel("Sleep", self)
        self.exprLabel.setObjectName("ExpressionLabel")
        self.exprLabel.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        font = self.exprLabel.font()
        font.setPointSize(12)
        font.setBold(True)
        self.exprLabel.setFont(font)

        h.addWidget(self.hamburger, 0)
        h.addStretch(1)
        h.addWidget(
            self.exprLabel, 0, QtCore.Qt.AlignmentFlag.AlignRight
        )

    def setHamburgerState(self, opened: bool) -> None:
        self.hamburger.setText("✕" if opened else "≡")

    def setExpressionText(self, text: str) -> None:
        self.exprLabel.setText(text)


    def setScale(self, scale: float) -> None:
        """
        Scale height and font sizes for hamburger + expression text.
        """
        base_h = 40
        self.setFixedHeight(int(base_h * scale))

        hamburger_px = int(18 * scale)
        expr_px = int(13 * scale)

        self.setStyleSheet(
            f"#StatusBarThin {{"
            f"  background-color: #090a0f;"
            f"  border-bottom: 1px solid #252835;"
            f"}}"
            f"QPushButton#Hamburger {{"
            f"  background: transparent;"
            f"  color: #f9fafb;"
            f"  border: none;"
            f"  font-size: {hamburger_px}px;"
            f"}}"
            f"QPushButton#Hamburger:hover {{"
            f"  color: #a5b4fc;"
            f"}}"
            f"QLabel#ExpressionLabel {{"
            f"  color: #e5e7ff;"
            f"  font-size: {expr_px}px;"
            f"  font-weight: 600;"
            f"}}"
        )
