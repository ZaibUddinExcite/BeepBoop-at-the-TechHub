# app/ui/application_window.py

from PyQt6 import QtCore, QtGui, QtWidgets
from app.system.settings import RES_DIR


class ApplicationsOverlay(QtWidgets.QWidget):
    """
    Full-screen in-window selector for BeepBoop applications.

    - Covers the main content area (like HistoryDialog).
    - Dark transparent veil over the face.
    - Big circular icon buttons (double radius vs user-mode buttons),
      with label text underneath each button.
    """

    applicationSelected = QtCore.pyqtSignal(str)
    closeRequested = QtCore.pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ApplicationsOverlay")

        # Base dimensions used to compute a scale factor so the
        # overlay "zooms" nicely on larger screens.
        self._base_width = 1280
        self._base_height = 720
        self._min_scale = 1.0   # don't shrink below designed size
        self._max_scale = 2.0   # avoid comically large buttons

        # Buckets we fill when building the UI so that resizeEvent
        # can rescale fonts and circular app buttons.
        self._app_buttons: list[QtWidgets.QPushButton] = []
        self._app_labels: list[QtWidgets.QLabel] = []
        self._close_button: QtWidgets.QPushButton | None = None
        self._title_label: QtWidgets.QLabel | None = None
        self._subtitle_label: QtWidgets.QLabel | None = None

        self._build_ui()
        # Initial pass so it looks right even on first show
        self._apply_scaling()

    # ------------------------------------------------------------------ #
    # Overlay painting (dark veil over face)
    # ------------------------------------------------------------------ #
    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        """
        Draw a semi-transparent black veil over whatever is behind this widget.
        The app tiles are children so they stay fully readable.
        """
        painter = QtGui.QPainter(self)
        color = QtGui.QColor(0, 0, 0, 160)  # slightly stronger than history veil
        painter.fillRect(self.rect(), color)
        super().paintEvent(event)

    # ------------------------------------------------------------------ #
    # UI setup
    # ------------------------------------------------------------------ #
    def _build_ui(self) -> None:
        self.setStyleSheet(
            """
            QWidget#ApplicationsOverlay {
                background-color: transparent;
            }
            QLabel#AppsTitleLabel {
                color: #f9fafb;
                font-weight: 700;
            }
            QLabel#AppsSubtitleLabel {
                color: #9ca3af;
            }
            QLabel#AppTileLabel {
                color: #e5e7eb;
                font-weight: 500;
            }
            """
        )


        main_layout = QtWidgets.QVBoxLayout(self)
        main_layout.setContentsMargins(24, 8, 24, 24)
        main_layout.setSpacing(20)

        # ---------- Header: title + close button ----------
        header = QtWidgets.QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(10)

        title_box = QtWidgets.QVBoxLayout()

        title_label = QtWidgets.QLabel("Application Window", self)
        title_label.setObjectName("AppsTitleLabel")
        title_label.setAlignment(
            QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter
        )

        # Store for scaling
        self._title_label = title_label

        title_box.addWidget(title_label)
        # ⛔ No subtitle any more

        header.addLayout(title_box)
        header.addStretch(1)

        close_btn = QtWidgets.QPushButton("✕", self)
        close_btn.setObjectName("AppsCloseButton")
        close_btn.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor))

        # Base circular size (will be scaled in _apply_scaling)
        close_btn.setFixedSize(72, 72)
        close_btn.setStyleSheet(
            """
            QPushButton#AppsCloseButton {
                font-size: 24px;
                color: white;
                background-color: rgba(40, 40, 40, 0.85);
                border: 2px solid rgba(100, 100, 100, 0.9);
                border-radius: 36px;      /* circle: width=height, radius = width/2 */
                padding: 10px;
            }
            QPushButton#AppsCloseButton:hover {
                background-color: rgba(60, 60, 60, 0.95);
            }
            QPushButton#AppsCloseButton:pressed {
                background-color: rgba(20, 20, 20, 1.0);
            }
            """
        )
        close_btn.clicked.connect(self.closeRequested.emit)
        header.addWidget(close_btn)

        # Keep for scaling
        self._close_button = close_btn


        main_layout.addLayout(header)

        # ---------- App grid ----------
        grid_container = QtWidgets.QWidget(self)
        grid_layout = QtWidgets.QGridLayout(grid_container)
        grid_layout.setContentsMargins(0, 10, 0, 0)
        grid_layout.setHorizontalSpacing(40)
        grid_layout.setVerticalSpacing(32)

        # Each tile: big circular button + label
        # We keep the same internal names used by Controller.launch_application:
        #   - "main_chat"
        #   - "tongue_game"
        #   - "bubble_pop"
        #   - "tictactoe_hand"
        #
        # Icons expected in res/ (PNG, white on transparent ideally):
        #   - app_main_chat.png
        #   - app_tongue_game.png
        #   - app_bubble_pop.png
        #   - app_tictactoe_hand.png
        #
        # If a file is missing, the button will show an emoji instead.

        row = 0
        col = 0

        tiles = [
            ("main_chat", "app_main_chat.png", "Main Chat", "💬"),
            ("tongue_game", "app_tongue_game.png", "Tongue Game", "👅"),
            ("bubble_pop", "app_bubble_pop.png", "Bubble Pop Game", "🫧"),
            ("tictactoe_hand", "app_tictactoe_hand.png", "Tic Tac Toe", "⭕"),
        ]

        for app_name, icon_file, label_text, fallback_emoji in tiles:
            tile = self._make_app_tile(
                app_name=app_name,
                icon_filename=icon_file,
                label_text=label_text,
                fallback_emoji=fallback_emoji,
            )
            grid_layout.addWidget(tile, row, col, QtCore.Qt.AlignmentFlag.AlignHCenter)

            col += 1
            if col >= 2:
                col = 0
                row += 1

        main_layout.addWidget(grid_container, 1, QtCore.Qt.AlignmentFlag.AlignHCenter)

    # ------------------------------------------------------------------ #
    # Helper to make one big round app button + text label
    # ------------------------------------------------------------------ #
    def _make_app_tile(
        self,
        app_name: str,
        icon_filename: str,
        label_text: str,
        fallback_emoji: str,
    ) -> QtWidgets.QWidget:

        container = QtWidgets.QWidget(self)
        v = QtWidgets.QVBoxLayout(container)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        v.setAlignment(QtCore.Qt.AlignmentFlag.AlignHCenter)

        btn = QtWidgets.QPushButton(container)
        btn.setObjectName("AppCircleButton")
        btn.setCursor(QtGui.QCursor(QtCore.Qt.CursorShape.PointingHandCursor))

        # Base circular size; scaling will change this but keep it square
        btn.setFixedSize(144, 144)
        btn.setStyleSheet(
            """
            QPushButton#AppCircleButton {
                font-size: 40px;
                color: white;
                background-color: rgba(40, 40, 40, 0.88);
                border: 2px solid rgba(100, 100, 100, 0.95);
                border-radius: 999px;   /* huge radius -> always a circle */
            }
            QPushButton#AppCircleButton:hover {
                background-color: rgba(60, 60, 60, 0.98);
            }
            QPushButton#AppCircleButton:pressed {
                background-color: rgba(20, 20, 20, 1.0);
            }
            """
        )


        icon_path = RES_DIR / icon_filename
        if icon_path.exists():
            icon = QtGui.QIcon(str(icon_path))
            btn.setIcon(icon)
            # Icon fills most of the circle, but with some padding
            btn.setIconSize(QtCore.QSize(96, 96))
            btn.setText("")
        else:
            # Fallback: emoji in the middle
            btn.setText(fallback_emoji)

        btn.clicked.connect(lambda: self.applicationSelected.emit(app_name))

        label = QtWidgets.QLabel(label_text, container)
        label.setObjectName("AppTileLabel")
        label.setAlignment(QtCore.Qt.AlignmentFlag.AlignHCenter)

        v.addWidget(btn, 0, QtCore.Qt.AlignmentFlag.AlignHCenter)
        v.addWidget(label, 0, QtCore.Qt.AlignmentFlag.AlignHCenter)

        # Track widgets for responsive scaling
        self._app_buttons.append(btn)
        self._app_labels.append(label)

        return container
    
    # ------------------------------------------------------------------ #
    # Responsive scaling
    # ------------------------------------------------------------------ #
    def _apply_scaling(self) -> None:
        w = max(1, self.width())
        h = max(1, self.height())
        scale_w = w / float(self._base_width)
        scale_h = h / float(self._base_height)
        scale = max(self._min_scale, min(self._max_scale, min(scale_w, scale_h)))

        # --- Title font: "Application Window" enlarges in fullscreen ---
        if self._title_label is not None:
            f = self._title_label.font()
            f.setPointSizeF(28 * scale)
            self._title_label.setFont(f)

        # --- App tile labels ---
        for lbl in self._app_labels:
            f = lbl.font()
            f.setPointSizeF(16 * scale)
            lbl.setFont(f)

        # --- App circular buttons (size + icon + radius + font) ---
        base_btn = 144
        base_icon = 96
        btn_size = int(base_btn * scale)
        icon_size = int(base_icon * scale)
        btn_radius = btn_size // 2
        btn_font_px = int(40 * scale)

        for btn in self._app_buttons:
            btn.setFixedSize(btn_size, btn_size)
            btn.setIconSize(QtCore.QSize(icon_size, icon_size))
            # Force circle by updating border-radius to half of current size
            btn.setStyleSheet(
                f"""
                QPushButton#AppCircleButton {{
                    font-size: {btn_font_px}px;
                    color: white;
                    background-color: rgba(40, 40, 40, 0.88);
                    border: 2px solid rgba(100, 100, 100, 0.95);
                    border-radius: {btn_radius}px;
                }}
                QPushButton#AppCircleButton:hover {{
                    background-color: rgba(60, 60, 60, 0.98);
                }}
                QPushButton#AppCircleButton:pressed {{
                    background-color: rgba(20, 20, 20, 1.0);
                }}
                """
            )

        # --- Close button (size + radius) ---
        if self._close_button is not None:
            base_close = 72
            close_size = int(base_close * scale)
            close_radius = close_size // 2

            self._close_button.setFixedSize(close_size, close_size)
            self._close_button.setStyleSheet(
                f"""
                QPushButton#AppsCloseButton {{
                    font-size: {int(24 * scale)}px;
                    color: white;
                    background-color: rgba(40, 40, 40, 0.85);
                    border: 2px solid rgba(100, 100, 100, 0.9);
                    border-radius: {close_radius}px;
                    padding: 10px;
                }}
                QPushButton#AppsCloseButton:hover {{
                    background-color: rgba(60, 60, 60, 0.95);
                }}
                QPushButton#AppsCloseButton:pressed {{
                    background-color: rgba(20, 20, 20, 1.0);
                }}
                """
            )

    def resizeEvent(self, event: QtGui.QResizeEvent) -> None:
        super().resizeEvent(event)
        self._apply_scaling()
