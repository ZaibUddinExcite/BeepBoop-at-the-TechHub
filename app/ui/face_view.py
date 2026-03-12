from app.system.sm import Expression
from app.system.settings import RES_DIR
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWebEngineCore import QWebEngineSettings
from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import QUrl
import os
import time
import logging

# Faceview - refers to facial expression display
# OK just contains logic for animations/expression
class FaceView(QWebEngineView):
    faceReady = QtCore.pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("FaceView")
        self.currentExpression = None
        self._page_loaded = False
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
        
        self.logger = logging.getLogger("FaceView")
        settings = self.settings()
        web_attributes = QWebEngineSettings.WebAttribute
        settings.setAttribute(web_attributes.PluginsEnabled, False)
        if hasattr(web_attributes, 'DnsPrefetchingEnabled'):
            settings.setAttribute(web_attributes.DnsPrefetchingEnabled, False)
        else:
            settings.setAttribute(web_attributes.DnsPrefetchEnabled, False)
        self.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.NoContextMenu)
        self.page().setBackgroundColor(QtGui.QColor("transparent"))
        
        face_html_path = os.path.join(RES_DIR, "robot_face_fullscreen.html")

        if not os.path.exists(face_html_path):
            self.setHtml("<body style='background-color:#111; color: #f00;'><h1>Error: HTML file not found.</h1></body>")
        else:
            url = QUrl.fromLocalFile(face_html_path)
            url.setQuery(f"v={time.time()}")
            self.load(url)
            self.loadFinished.connect(self._on_load_finished)

    def _on_load_finished(self, ok):
        if ok:
            self._page_loaded = True
            if self.currentExpression:
                self.setExpression(self.currentExpression)
            self.faceReady.emit()
        else:
            print("Failed to load robot_face_fullscreen.html")

    def setExpression(self, expr: Expression):
        self.logger.info(f"Face Expression set to {expr}.")
        if self.currentExpression == expr and self._page_loaded:
            return
        self.currentExpression = expr
        if self._page_loaded:
            self.page().runJavaScript(f"setRobotState('{expr.value}');")