# Entry Point

import sys
from PyQt6 import QtCore, QtGui, QtWidgets
from app.ui.main_window import MainWindow
from app.io.audio.audio_control import AudioController
from app.ai.llm import BeepBoopLLM
from app.system.core_controller import Controller
from app.system.settings import HOME_TESTING
from app.system.logging_handler import LoggingHandler

import logging
import os

APP_TITLE = "BeepBoop"

if not HOME_TESTING:
    from app.io.motion.motor import MotorController
    from app.io.motion.servo import ServoController
    from app.io.motion.sensor import MotionDetectorThread
    from app.io.image.camera import PresenceDetector 
    from app.io.audio.sound_direction import SoundDirectionThread

# TASKLIST
# Extract just text from ai response

def main():
    """
    Initializes the Qt application, sets the visual style and color palette,
    creates the main window, and starts the program's event loop.
    """
    
    try:
        QtGui.QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
            QtCore.Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    except Exception:
        pass

    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationDisplayName(APP_TITLE)

    QtWidgets.QApplication.setStyle("Fusion")
    
    pal = app.palette()
    pal.setColor(pal.ColorRole.Window, QtGui.QColor("#0b0b0c"))
    pal.setColor(pal.ColorRole.Base, QtGui.QColor("#111111"))
    pal.setColor(pal.ColorRole.AlternateBase, QtGui.QColor("#151515"))
    pal.setColor(pal.ColorRole.Text, QtGui.QColor("#e6e6e6"))
    pal.setColor(pal.ColorRole.Button, QtGui.QColor("#111111"))
    pal.setColor(pal.ColorRole.ButtonText, QtGui.QColor("#e6e6e6"))
    pal.setColor(pal.ColorRole.WindowText, QtGui.QColor("#e6e6e6"))
    pal.setColor(pal.ColorRole.ToolTipBase, QtGui.QColor("#222222"))
    pal.setColor(pal.ColorRole.ToolTipText, QtGui.QColor("#e6e6e6"))
    app.setPalette(pal)
    
    win = MainWindow()
    audio = AudioController()

    # NEW: feed mic loudness into the user-mode visualizer
    audio.micLevelChanged.connect(win.update_mic_visualizer_level)


    # TODO: update this to work with home testing
    llm = BeepBoopLLM()
    logging_handler = LoggingHandler()


    log_format = logging.Formatter(fmt="[%(asctime)s] {%(name)s: "
                                       "%(levelname)s} - %(message)s",
                                    datefmt="%Y-%m-%d %H:%M:%S")
    log_handler = logging.StreamHandler()
    log_handler.setFormatter(log_format)

    logger = logging.Logger("Root")
    main_window_logger = logging.getLogger("MainWindow")
    controller_logger = logging.getLogger("CoreController")
    audio_logger = logging.getLogger("AudioController")
    audio_stream_logger = logging.getLogger("AudioStream")
    tts_logger = logging.getLogger("TTS")
    stt_logger = logging.getLogger("STT")
    loggers = [logger, main_window_logger, controller_logger, audio_logger,
               audio_stream_logger, tts_logger, stt_logger]

    for l in loggers:
        l.handlers.clear()
        l.propagate = False
        l.addHandler(log_handler)
        l.setLevel(logging.DEBUG)

    logger.info(f"HOME_TESTING: {HOME_TESTING}")

    if not HOME_TESTING:
        motor = MotorController(logging_handler=logging_handler)
        servo = ServoController(logging_handler=logging_handler)
        presence = PresenceDetector(
                    camera_index=0,
                    show_preview=False  # Set to True for debugging the camera feed
                )
        motion_thread = MotionDetectorThread()
        sound_direction_thread = SoundDirectionThread()

        control = Controller(win, audio, llm, motor, servo, presence,
                            motion_thread, sound_direction_thread, logging_handler)
    
    else:
        control = Controller(win, audio, llm, logging_handler)

    win.showFullScreen()


    sys.exit(app.exec())

if __name__ == "__main__":
    main()