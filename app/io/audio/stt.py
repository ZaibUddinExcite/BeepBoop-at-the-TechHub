import os

from PyQt6.QtCore import pyqtSignal, QObject
import speech_recognition as sr
import logging



# --- GLOBAL HARDWARE CONFIGURATION ---
_mic_device_index = os.getenv("BEEPBOOP_STT_MIC_DEVICE_INDEX", "").strip()
MIC_DEVICE_INDEX = int(_mic_device_index) if _mic_device_index else None
SAMPLE_RATE = 16000
# -------------------------------------

def is_wake_phrase(text: str) -> bool:
    """
    A simple function to determine if an input string contains
    a select wake word.
    """

    # Empty string passed, definitely not the wake word.
    if not text:
        return False
    
    # transform to lowercase to match with the wordlist
    text = text.lower()
    WAKE_WORDS = ["hello", "hi", "hey", "beep", "boop"]

    # returns true if any word in the input string is found a wakeword.
    return any(word in text for word in WAKE_WORDS)

class STTListener(QObject):
    wakeHeard = pyqtSignal()
    sttReady = pyqtSignal(object)
    sttFailed = pyqtSignal(str)

    def __init__(self, parent=None):
        """
        Sets up microphone and speech recognition models.
        """

        super().__init__(parent)

        self.recognizer = sr.Recognizer()
        self.microphone = sr.Microphone(
            device_index=MIC_DEVICE_INDEX, 
            sample_rate=SAMPLE_RATE
        )
        self.background_listener = None
        self._is_listening_for_wake_word = False

        self.logger = logging.getLogger("STT")

        self.logger.info("Calibrating for ambient noise")
        with self.microphone as source:
            self.recognizer.adjust_for_ambient_noise(source, duration=1.5)

        self.logger.debug("Initial energy threshold: "
                          f"{self.recognizer.energy_threshold}")
        

    def _wake_word_callback(self, recognizer, audio):
        """
        
        """

        if not self._is_listening_for_wake_word:
            return
        
        self.logger.info("Wake listener processing audio...")

        try:
            text = recognizer.recognize_google(audio)
            self.logger.info(f"Wake listener heard: '{text}'")
            if is_wake_phrase(text):
                self.logger.info("WAKE WORD DETECTED!")
                self.wakeHeard.emit()
        except sr.UnknownValueError:
            pass
        except Exception as e:
            self.logger.error(f"Error in wake word callback: {e}")


    def _stt_callback(self, audio):
        """
        Use when audio has been collected. Sends the audio as
        text.
        """

        if self._is_listening_for_wake_word:
            return
        self.logger.info("STT captured audio phrase, emitting for processing.")
        self.sttReady.emit(audio)
        self.stop_stt_listening()  # Stop after one successful capture


    def start_background_listener(self):
        """
        Begins listening in the background for microphone input.
        """

        if self.background_listener is not None:
            return
        self.background_listener = self.recognizer.listen_in_background(
            self.microphone, self._master_callback, phrase_time_limit=5
        )
        self.logger.info("Master background listener is now active.")


    def _master_callback(self, recognizer, audio):
        """
        Decides which callback to use, dependent on whether or not
        the bot is asleep or awake.
        """

        if self._is_listening_for_wake_word:
            self._wake_word_callback(recognizer, audio)
        else:
            self._stt_callback(audio)


    def start_wake_word_listening(self):
        """
        Sets the bot to idle, waiting for the wake word.
        """

        self.logger.info("Switching to WAKE WORD mode.")
        self._is_listening_for_wake_word = True


    def stop_wake_word_listening(self):
        """
        Bot is awake - stop listening.
        """

        self._is_listening_for_wake_word = False


    def start_stt_listening(self):
        """
        ...same thing as the last function? not entirely sure what
        this is for
        """

        self.logger.info("Switching to STT mode.")
        self._is_listening_for_wake_word = False


    def stop_stt_listening(self):
        """
        Do. Absolutely. Nothing.
        god I love functions like this
        """
        # This doesn't stop the background thread, just our interest in its results
        pass


    def stop_all(self):
        """
        Stops all? I think stop_listening is a weird name for what I've gathered
        it performs, but could be wrong. more investigation on that needed.
        """
        if self.background_listener:
            self.background_listener(wait_for_stop=True)
            self.background_listener = None
            self.logger.info("Master background listener stopped.")
