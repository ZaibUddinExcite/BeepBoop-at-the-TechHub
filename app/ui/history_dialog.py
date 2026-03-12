from __future__ import annotations

from typing import List, Dict
from app.system.settings import RES_DIR
import app.system.settings as settings

from PyQt6 import QtWidgets, QtCore, QtGui


class HistoryDialog(QtWidgets.QWidget):
    """
    Full-page chat window embedded in MainWindow.

    - Shows chat bubbles in a scroll area.
    - Top-right: clear-memory + back buttons.
    - Bottom: footer area where MainWindow can insert ChatArea.
    """

    clearMemoryRequested = QtCore.pyqtSignal()
    backRequested = QtCore.pyqtSignal()

    def __init__(self, history: List[Dict], parent=None):
        super().__init__(parent)

        # Give this widget a name so QSS can target it specifically
        self.setObjectName("HistoryDialog")

        # Track all message bubbles so we can update width and font size
        self._bubbles: list[QtWidgets.QLabel] = []
        self._bubble_is_user: list[bool] = []

        # Track avatar icons/labels so we can resize them on fullscreen
        self._avatars: list[QtWidgets.QLabel] = []
        self._avatar_is_user: list[bool] = []

        self._bottom_padding: int = 0

        # Track placeholder text labels ("no history", "cleared")
        self._placeholder_label: QtWidgets.QLabel | None = None

        # Current UI scale (MainWindow will call setScale with >1.0 in fullscreen)
        self._scale: float = 1.0
        self._base_bubble_font_px: int = 28
        self._base_placeholder_font_px: int = 14
        self._base_avatar_px: int = 32

        # Clear icon for user-mode button (loaded from RES_DIR if present)
        self._clear_icon: QtGui.QIcon | None = None


        self._load_robot_icon()
        self._load_clear_icon()
        self._build_ui()
        self.set_history(history)
        # Ensure we start with a consistent circular style at scale 1.0
        self.setScale(1.0)

    # ------------------------------------------------------------------ #
    # Overlay painting (dark veil over face)
    # ------------------------------------------------------------------ #
    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        """
        Draw a semi-transparent black veil over whatever is behind this widget.
        The chat bubbles/header are children so they stay fully readable.
        """
        painter = QtGui.QPainter(self)
        color = QtGui.QColor(0, 0, 0, 128)  # ≈ 50% opacity
        painter.fillRect(self.rect(), color)
        super().paintEvent(event)

    # ------------------------------------------------------------------ #
    # UI setup
    # ------------------------------------------------------------------ #
    def _build_ui(self) -> None:
        # 50% overlay background; actual veil is drawn in paintEvent
        self.setStyleSheet(
            """
            QWidget#HistoryDialog {
                background-color: rgba(0, 0, 0, 0.5);
            }
            QPushButton {
                border-radius: 18px;
                padding: 6px 14px;
                border: none;
                font-size: 13px;
            }
            QPushButton#ClearButton {
                background-color: #f97373;
                color: white;
            }
            QPushButton#ClearButton:hover {
                background-color: #f05252;
            }
            QPushButton#BackButton {
                background-color: #e4e7ff;
                color: #4b4b63;
            }
            QPushButton#BackButton:hover {
                background-color: #c7d2ff;
            }
            """
        )

        main_layout = QtWidgets.QVBoxLayout(self)
        # Padding so header buttons don't touch the edges
        main_layout.setContentsMargins(24, 24, 24, 12)
        main_layout.setSpacing(10)

        # ---------------- Header (right side buttons only) --------------
        header_layout = QtWidgets.QHBoxLayout()
        header_layout.setSpacing(8)

        header_layout.addStretch()  # everything pushed to the right

        # Clear-memory button
        self.clear_button = QtWidgets.QPushButton("Clear Memory", self)
        self.clear_button.setObjectName("ClearButton")
        self.clear_button.setCursor(
            QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        )
        self.clear_button.setToolTip("Clear conversation history")
        self.clear_button.clicked.connect(self._on_clear_clicked)
        header_layout.addWidget(self.clear_button)

        # Back/close button
        self.back_button = QtWidgets.QPushButton("✕", self)
        self.back_button.setObjectName("BackButton")
        self.back_button.setCursor(
            QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        )
        self.back_button.setToolTip("Close history")
        self.back_button.setFixedWidth(34)  # original rectangular width
        self.back_button.clicked.connect(self.backRequested.emit)
        header_layout.addWidget(self.back_button)

        main_layout.addLayout(header_layout)

        # ---------------- Scroll area with messages ---------------------
        self.scroll_area = QtWidgets.QScrollArea(self)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(
            QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.scroll_area.setFrameShape(QtWidgets.QFrame.Shape.NoFrame)
        self.scroll_area.setStyleSheet(
            "QScrollArea { background: transparent; border: none; }"
            "QScrollArea > QWidget { background: transparent; }"
        )

        self.scroll_content = QtWidgets.QWidget()
        self.scroll_content.setStyleSheet("background: transparent;")

        self.messages_layout = QtWidgets.QVBoxLayout(self.scroll_content)
        self.messages_layout.setContentsMargins(6, 6, 6, 6)
        self.messages_layout.setSpacing(10)
        self.messages_layout.addStretch()

        self.scroll_area.setWidget(self.scroll_content)
        main_layout.addWidget(self.scroll_area, 1)

        # ---------------- Footer (ChatArea goes here) -------------------
        self.footer_container = QtWidgets.QWidget(self)
        self.footer_layout = QtWidgets.QVBoxLayout(self.footer_container)
        self.footer_layout.setContentsMargins(0, 4, 0, 0)
        self.footer_layout.setSpacing(0)
        main_layout.addWidget(self.footer_container, 0)


    def showEvent(self, event: QtGui.QShowEvent) -> None:
        """
        Whenever the dialog is shown, reapply scaling so buttons/bubbles
        match the current fullscreen scale.
        """
        super().showEvent(event)
        self.setScale(self._scale)


    # ------------------------------------------------------------------ #
    # Footer injection (ChatArea)
    # ------------------------------------------------------------------ #
    def set_footer_widget(self, widget: QtWidgets.QWidget | None) -> None:
        """Place ChatArea (or any widget) in the footer."""
        while self.footer_layout.count():
            item = self.footer_layout.takeAt(0)
            if item.widget():
                item.widget().setParent(None)

        if widget is not None:
            self.footer_layout.addWidget(widget)

    # ------------------------------------------------------------------ #
    # Icon loading
    # ------------------------------------------------------------------ #
    def _load_robot_icon(self) -> None:
        """Load robot avatar icon from res/robot_chat_icon.png if present."""
        self.robot_pixmap: QtGui.QPixmap | None = None
        try:
            icon_path = RES_DIR / "robot_chat_icon.png"
            if icon_path.exists():
                pm = QtGui.QPixmap(str(icon_path))
                if not pm.isNull():
                    self.robot_pixmap = pm
        except Exception:
            self.robot_pixmap = None

    def _load_clear_icon(self) -> None:
        """
        Load clear-history icon, if you add one to res.
        Suggested filename: clear_history.png (32x32 or 48x48, white on transparent).
        """
        self._clear_icon = None
        try:
            icon_path = RES_DIR / "clear_history.png"
            if icon_path.exists():
                self._clear_icon = QtGui.QIcon(str(icon_path))
        except Exception:
            self._clear_icon = None

    # ------------------------------------------------------------------ #
    # History population
    # ------------------------------------------------------------------ #
    def _remove_placeholder_label(self) -> None:
        """Remove any 'no history' / 'history cleared' placeholder label."""
        if self._placeholder_label is None:
            return
        for i in range(self.messages_layout.count()):
            item = self.messages_layout.itemAt(i)
            if item.widget() is self._placeholder_label:
                w = self._placeholder_label
                self.messages_layout.removeWidget(w)
                w.deleteLater()
                break
        self._placeholder_label = None

    def set_history(self, history: List[Dict]) -> None:
        """Rebuild the whole history from a list of {sender, text} dicts."""
        # Remove trailing stretch
        if self.messages_layout.count() > 0:
            self.messages_layout.takeAt(self.messages_layout.count() - 1)
        # Clear existing items
        self._bubbles.clear()
        self._bubble_is_user.clear()
        self._avatars.clear()
        self._avatar_is_user.clear()
        self._placeholder_label = None

        while self.messages_layout.count():
            child = self.messages_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
            elif child.layout():
                self._delete_layout(child.layout())

        if not history:
            empty_label = QtWidgets.QLabel(
                "No conversation history yet.", self.scroll_content
            )
            empty_label.setObjectName("PlaceholderLabel")
            empty_label.setStyleSheet(
                "color: #8b8ca5; font-size: 14px; "
                "font-family: 'Poppins','Segoe UI','Sans-Serif';"
            )
            empty_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignHCenter)
            self.messages_layout.addWidget(empty_label)
            self._placeholder_label = empty_label
        else:
            for message in history:
                sender = message.get("sender")
                text = message.get("text", "")
                self._add_message_bubble(sender, text)

        self.messages_layout.addStretch(1)
        self._scroll_to_bottom()

    def append_message(self, sender: str, text: str) -> None:
        """
        Append a single message at the bottom (for live updates).
        Called by MainWindow for both user + bot messages.
        """
        # Remove any "no history" / "history cleared" placeholder
        self._remove_placeholder_label()

        # Remove trailing stretch, if any
        if self.messages_layout.count() > 0:
            self.messages_layout.takeAt(self.messages_layout.count() - 1)

        self._add_message_bubble(sender, text)
        self.messages_layout.addStretch(1)
        self._scroll_to_bottom()

    def _scroll_to_bottom(self) -> None:
        """Scroll to the very bottom after the layout has settled."""
        if not hasattr(self, "scroll_area"):
            return

        bar = self.scroll_area.verticalScrollBar()

        self.scroll_content.adjustSize() # Auto-scrolling fix

        QtCore.QTimer.singleShot(0, lambda: bar.setValue(bar.maximum()))

    # ------------------------------------------------------------------ #
    # Bubble width behaviour on resize
    # ------------------------------------------------------------------ #
    def resizeEvent(self, event: QtGui.QResizeEvent) -> None:
        """
        When the window goes fullscreen or changes size, re-compute the
        wrapping width for all existing bubbles.
        """
        super().resizeEvent(event)
        self._update_bubble_widths()

    def _update_bubble_widths(self) -> None:
        """
        Make every message bubble use nearly the full viewport width,
        so wrapping always matches the current screen size, while still
        letting short messages keep a small bubble.
        """
        if not hasattr(self, "scroll_area"):
            return

        viewport = self.scroll_area.viewport()
        viewport_w = viewport.width() if viewport is not None else self.width()
        if viewport_w <= 0:
            return

        # Leave room for avatar + side margins
        max_width = max(120, viewport_w - 80)

        for bubble in self._bubbles:
            bubble.setMaximumWidth(max_width)
            bubble.updateGeometry()

    # ------------------------------------------------------------------ #
    # Bubble creation
    # ------------------------------------------------------------------ #
    def _add_message_bubble(self, sender: str, text: str) -> None:
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(8)

        is_user = sender == "user"
        is_bot_like = not is_user  # any non-user

        bubble = QtWidgets.QLabel(text, self.scroll_content)
        bubble.setWordWrap(True)
        bubble.setTextInteractionFlags(
            QtCore.Qt.TextInteractionFlag.TextSelectableByMouse
        )

        bubble.setSizePolicy(
            QtWidgets.QSizePolicy.Policy.Preferred,
            QtWidgets.QSizePolicy.Policy.Preferred,
        )

        # Apply bubble style with current scale
        self._style_bubble(bubble, is_user)

        # Avatar --------------------------------------------------------
        avatar_label = QtWidgets.QLabel(self.scroll_content)

        if is_bot_like and self.robot_pixmap is not None:
            # Robot avatar (use pixmap; style helper will resize)
            avatar_label.setPixmap(self.robot_pixmap)
        else:
            # Text avatar; actual style (font size, radius) in _style_avatar
            avatar_label.setText("U" if is_user else "S")

        self._style_avatar(avatar_label, is_user)

        # Layout: user on the right, bot on the left
        if is_user:
            row.addStretch(1)
            row.addWidget(bubble)
            row.addWidget(avatar_label)
        else:
            row.addWidget(avatar_label)
            row.addWidget(bubble)
            row.addStretch(1)

        self.messages_layout.addLayout(row)

        # Track bubble + avatar so we can rescale on fullscreen toggle
        self._bubbles.append(bubble)
        self._bubble_is_user.append(is_user)
        self._avatars.append(avatar_label)
        self._avatar_is_user.append(is_user)

        # Defer initial width calculation to after layout is ready
        QtCore.QTimer.singleShot(0, self._update_bubble_widths)



    def _style_bubble(self, bubble: QtWidgets.QLabel, is_user: bool) -> None:
        """
        Apply the correct font size + colours to a message bubble
        based on current scale and sender type.
        """
        font_px = int(self._base_bubble_font_px * self._scale)
        if is_user:
            bubble.setStyleSheet(
                "QLabel { background-color: #a855f7; color: white; "
                "border-radius: 18px; padding: 10px 14px; "
                f"font-size: {font_px}px; font-family: 'Poppins', 'Segoe UI', 'Sans-Serif'; }}"
            )
        else:
            bubble.setStyleSheet(
                "QLabel { background-color: white; color: #4b4b63; "
                "border-radius: 18px; padding: 10px 14px; "
                f"font-size: {font_px}px; font-family: 'Poppins', 'Segoe UI', 'Sans-Serif'; }}"
            )

    def _style_avatar(self, avatar_label: QtWidgets.QLabel, is_user: bool) -> None:
        """
        Apply size and style to avatar labels (user or robot icon) based on scale.
        """
        size = int(self._base_avatar_px * self._scale)
        avatar_label.setFixedSize(size, size)

        if avatar_label.pixmap() is not None and self.robot_pixmap is not None and not is_user:
            # Robot avatar: scale from original robot pixmap
            avatar = self.robot_pixmap.scaled(
                size,
                size,
                QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                QtCore.Qt.TransformationMode.SmoothTransformation,
            )
            avatar_label.setPixmap(avatar)
        else:
            # Text avatar (fallback)
            font_px = int(14 * self._scale)
            avatar_label.setPixmap(QtGui.QPixmap())  # clear any old pixmap
            avatar_label.setStyleSheet(
                "QLabel { background-color: #cbd5f5; border-radius: "
                f"{size // 2}px; color: #4b4b63; font-size: {font_px}px; "
                "font-weight: 600; qproperty-alignment: 'AlignCenter'; }"
            )

    # ------------------------------------------------------------------ #
    # Bottom padding (so mic/input don't cover last message)
    # ------------------------------------------------------------------ #
    def set_bottom_padding(self, padding: int) -> None:
        """
        Reserve some vertical space at the bottom so that floating controls
        (mic button + user text input bar) do not cover the last messages.
        """
        self._bottom_padding = max(0, int(padding))
        l, t, r, _ = self.messages_layout.getContentsMargins()
        self.messages_layout.setContentsMargins(l, t, r, 6 + self._bottom_padding)
        QtCore.QTimer.singleShot(0, self._scroll_to_bottom)

    # ------------------------------------------------------------------ #
    # Actions
    # ------------------------------------------------------------------ #
    def _on_clear_clicked(self) -> None:
        """Clear visible history and notify controller."""
        # Clear existing items
        self._bubbles.clear()
        self._bubble_is_user.clear()
        self._avatars.clear()
        self._avatar_is_user.clear()
        self._placeholder_label = None


        while self.messages_layout.count():
            child = self.messages_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
            elif child.layout():
                self._delete_layout(child.layout())

        empty_label = QtWidgets.QLabel(
            "Conversation history cleared.", self.scroll_content
        )
        empty_label.setObjectName("PlaceholderLabel")
        empty_label.setStyleSheet(
            "color: #8b8ca5; font-size: 14px; "
            "font-family: 'Poppins','Segoe UI','Sans-Serif';"
        )
        empty_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignHCenter)
        self.messages_layout.addWidget(empty_label)
        self.messages_layout.addStretch(1)
        self._placeholder_label = empty_label

        self.clearMemoryRequested.emit()

    def _delete_layout(self, layout: QtWidgets.QLayout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                self._delete_layout(item.layout())

    def setScale(self, scale: float) -> None:
        """
        Scale header buttons, avatars, and chat bubble font sizes.
        Used for both Developer and User (immersive) modes so they
        look consistent and zoom in fullscreen.
        """
        self._scale = max(0.5, float(scale))

        # ---------------- Header buttons (always circular) -------------
        base_size = 72
        size = int(base_size * self._scale)
        radius = size // 2
        icon_size = int(36 * self._scale)
        header_font_px = int(24 * self._scale)

        # Clear button
        self.clear_button.setObjectName("HistoryClearButton")
        self.clear_button.setFixedSize(size, size)
        if self._clear_icon is not None:
            self.clear_button.setIcon(self._clear_icon)
            self.clear_button.setIconSize(QtCore.QSize(icon_size, icon_size))
            self.clear_button.setText("")
        else:
            if not self.clear_button.text():
                self.clear_button.setText("🧹")

        self.clear_button.setStyleSheet(
            f"""
            QPushButton#HistoryClearButton {{
                font-size: {header_font_px}px;
                color: white;
                background-color: rgba(40, 40, 40, 0.85);
                border: 2px solid rgba(100, 100, 100, 0.9);
                border-radius: {radius}px;
                padding: 10px;
            }}
            QPushButton#HistoryClearButton:hover {{
                background-color: rgba(60, 60, 60, 0.95);
            }}
            QPushButton#HistoryClearButton:pressed {{
                background-color: rgba(20, 20, 20, 1.0);
            }}
            """
        )

        # Back / close button
        self.back_button.setObjectName("HistoryBackButton")
        self.back_button.setFixedSize(size, size)
        self.back_button.setText("✕")
        self.back_button.setStyleSheet(
            f"""
            QPushButton#HistoryBackButton {{
                font-size: {header_font_px}px;
                color: white;
                background-color: rgba(40, 40, 40, 0.85);
                border: 2px solid rgba(100, 100, 100, 0.9);
                border-radius: {radius}px;
                padding: 10px;
            }}
            QPushButton#HistoryBackButton:hover {{
                background-color: rgba(60, 60, 60, 0.95);
            }}
            QPushButton#HistoryBackButton:pressed {{
                background-color: rgba(20, 20, 20, 1.0);
            }}
            """
        )

        # ---------------- Message bubbles ----------------
        for bubble, is_user in zip(self._bubbles, self._bubble_is_user):
            self._style_bubble(bubble, is_user)

        # ---------------- Avatars (user + robot icons) -----------------
        for avatar_label, is_user in zip(self._avatars, self._avatar_is_user):
            self._style_avatar(avatar_label, is_user)

        # ---------------- Placeholder label (no history / cleared) -----
        if self._placeholder_label is not None:
            placeholder_px = int(self._base_placeholder_font_px * self._scale)
            self._placeholder_label.setStyleSheet(
                "color: #8b8ca5; "
                f"font-size: {placeholder_px}px; "
                "font-family: 'Poppins','Segoe UI','Sans-Serif';"
            )
