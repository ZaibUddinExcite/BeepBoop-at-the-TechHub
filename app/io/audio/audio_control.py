from app.system.settings import APP_TITLE, USE_EDGE_TTS, EDGE_TTS_VOICE, EDGE_TTS_RATE, EDGE_TTS_PITCH, INACTIVITY_MS, INTRO_TEXT, SILENCE_LIMIT_SECONDS, SPEECH_THRESHOLD, MAX_RECORD_SECONDS
from app.system.settings import APP_TITLE, USE_EDGE_TTS, EDGE_TTS_VOICE, EDGE_TTS_RATE, EDGE_TTS_PITCH, INACTIVITY_MS, INTRO_TEXT, SILENCE_LIMIT_SECONDS, SPEECH_THRESHOLD, MAX_RECORD_SECONDS
from app.io.audio.tts import TTSSpeaker

from PyQt6.QtCore import pyqtSignal, QObject, QThread

import speech_recognition as sr
import sounddevice as sd

import numpy as np

import queue
import time
import threading
import sys
from multiprocessing import Process
import logging

# --- HARDWARE CONFIGURATION ---
MIC_DEVICE_INDEX = None  # None = System Default
MIC_CHANNELS = 1
SAMPLE_RATE = 16000 
# -------------------------------------

def is_wake_phrase(text: str) -> bool:
    if not text: return False
    text = text.lower()
    WAKE_WORDS = ["hello", "hi", "hey", "beep", "boop"]
    return any(word in text for word in WAKE_WORDS)

class AudioStreamThread(QThread):
    def __init__(self, device, channels, samplerate, parent=None):
        super().__init__(parent)
        self.device, self.channels, self.samplerate = device, channels, samplerate
        self.listeners = []
        self._stop_requested = False
        self.logger = logging.getLogger("AudioStream")

    def add_listener(self, q):
        self.listeners.append(q)

    def stop(self):
        self._stop_requested = True
        self.logger.info("AudioStreamThread stop requested.")

    def run(self):
        self.logger.info("AudioStreamThread starting...")
        try:
            def callback(indata, frames, time, status):
                if status: print(f"Audio callback status: {status}", file=sys.stderr)
                mono_data = np.mean(indata, axis=1)
                audio_bytes = (mono_data * 32767).astype(np.int16).tobytes()
                for q in self.listeners:
                    if not q.full():
                        q.put(audio_bytes)

            with sd.InputStream(device=self.device, channels=self.channels, samplerate=self.samplerate, callback=callback):
                self.logger.info("Audio stream is open and running.")
                while not self._stop_requested:
                    self.msleep(100)
        except Exception as e:
            self.logger.error(f"FATAL AUDIO STREAM ERROR: {e}")
        print("DEBUG: AudioStreamThread stopped.")

class AudioController(QObject):
    wakeHeard = pyqtSignal()
    sttReady = pyqtSignal(object)
    sttFailed = pyqtSignal(str)
    ttsReady = pyqtSignal()
    ttsFinished = pyqtSignal()
    
    speechDetected = pyqtSignal()
    micLevelChanged = pyqtSignal(float)

    def __init__(self, parent=None):
        super().__init__(parent)

        self.TTS = TTSSpeaker(EDGE_TTS_VOICE,
                              EDGE_TTS_RATE, EDGE_TTS_PITCH)

        self.recognizer = sr.Recognizer()
        self.recognizer.energy_threshold = 4000
        self.recognizer.dynamic_energy_threshold = True

        self._is_listening_for_wake_word = False
        self._is_listening_for_stt = False
        self._is_passive_waiting = False 

        self.audio_queue = queue.Queue(maxsize=100)
        self.stt_processing_event = threading.Event()

        self.audio_stream = AudioStreamThread(MIC_DEVICE_INDEX, MIC_CHANNELS, SAMPLE_RATE)
        self.audio_stream.add_listener(self.audio_queue)
        
        self.processing_thread = threading.Thread(target=self._process_audio_loop, daemon=True)

        self._reset_stt_timers = False 

        self._reset_stt_timers = False 

        self.logger = logging.getLogger("AudioController")
    def speak_text(self, text: str):
        """
        Synthesizes and plays text.
        """
        # 1. Stop Mic
        self.logger.info("Pausing microphone for playback...")
        self.audio_stream.stop()
        self.audio_stream.wait() 

        # 2. Create TTS Thread
        thread = TTSThread(text, self.TTS)
        
        # CONNECT SIGNALS:
        # When the thread says "Ready" (File generated, loaded to RAM),
        # we emit the AudioController's signal. This triggers the UI update above.
        thread.ttsReady.connect(self.ttsReady.emit)
        
        # Hook up finish event to restart Mic
        thread.ttsFinished.connect(self._on_tts_finished)
        
        self.logger.info("TTS Thread started.")
        tts_threads.append(thread)
        thread.start()

    def _on_tts_finished(self):
        """Called when speaking is done. Restarts the mic."""
        self.ttsFinished.emit()
        self.logger.info("Playback finished. Resuming microphone...")
        
        # Restart the stream thread
        if self.audio_stream.isFinished():
            # We need to recreate the thread object because QThreads cannot be restarted once finished
            self.audio_stream = AudioStreamThread(MIC_DEVICE_INDEX, MIC_CHANNELS, SAMPLE_RATE)
            self.audio_stream.add_listener(self.audio_queue)
            self.audio_stream.start()

    def start_passive_listening(self):
        self.logger.info("Switching to PASSIVE WAITING (Conversational Mode).")
        self._is_listening_for_wake_word = False
        self._is_listening_for_stt = False
        self._is_passive_waiting = True

    def _process_audio_loop(self):
        accumulated_audio = bytearray()
        
        last_speech_time = time.time()
        recording_start_time = time.time()
        has_started_speaking = False

        while True:
            if self.thread().isInterruptionRequested():
                break
            
            # Reset timers if a new session was started manually
            if self._reset_stt_timers:
                recording_start_time = time.time()
                last_speech_time = time.time()
                has_started_speaking = False
                self._reset_stt_timers = False
            # ----------------------


            
            # Reset timers if a new session was started manually
            if self._reset_stt_timers:
                recording_start_time = time.time()
                last_speech_time = time.time()
                has_started_speaking = False
                self._reset_stt_timers = False
            # ----------------------


            if not self.audio_stream.isRunning():
                time.sleep(0.1)
                continue

            # Stage 1: Explicit UI Commands
            if self.stt_processing_event.is_set():
                if len(accumulated_audio) > 0:
                    self.logger.info("STT processing triggered by button.")
                    self._process_stt(bytes(accumulated_audio))
                accumulated_audio.clear()
                self.stt_processing_event.clear()
                has_started_speaking = False

            # Stage 2: Ingest Audio
            try:
                while not self.audio_queue.empty():
                    chunk = self.audio_queue.get_nowait()
                    
                    # Visualizer Logic (Protected against crash)
                    if self._is_listening_for_stt:
                        data = np.frombuffer(chunk, dtype=np.int16)
                        if data.size:
                            f = data.astype(np.float32) / 32768.0
                            rms = float(np.sqrt(np.mean(f * f)))
                            level = max(0.0, min(1.0, rms * 6.0))
                            try:
                                self.micLevelChanged.emit(level)
                            except RuntimeError:
                                return # Exit loop if object deleted

                    if self._is_listening_for_stt or self._is_listening_for_wake_word:
                        accumulated_audio.extend(chunk)

                    if self._is_listening_for_stt or self._is_passive_waiting:
                        audio_array = np.frombuffer(chunk, dtype=np.int16)
                        volume = np.abs(audio_array).mean()

                        # Passive Mode
                        if self._is_passive_waiting:
                            if volume > SPEECH_THRESHOLD:
                                self.logger.info(f"Voice detected (Vol: {volume:.0f})! Switching to STT.")
                                self._is_passive_waiting = False
                                self._is_listening_for_stt = True
                                has_started_speaking = True
                                last_speech_time = time.time()
                                recording_start_time = time.time()
                                
                                try:
                                    self.speechDetected.emit()
                                except RuntimeError: return
                                
                                accumulated_audio.extend(chunk)

                        # Active STT
                        elif self._is_listening_for_stt:
                            if volume > SPEECH_THRESHOLD:
                                if not has_started_speaking:
                                    self.logger.debug("Voice detected - Speech started.")
                                has_started_speaking = True
                                last_speech_time = time.time()

            except queue.Empty:
                pass 

            # Stage 3: Process Audio
            if self._is_listening_for_wake_word:
                bytes_limit = int(3 * SAMPLE_RATE * 2) 
                if len(accumulated_audio) > bytes_limit:
                    accumulated_audio = accumulated_audio[-bytes_limit:]
                
                if len(accumulated_audio) >= int(1.0 * SAMPLE_RATE * 2):
                    self._process_wake_word(bytes(accumulated_audio))

            elif self._is_listening_for_stt:
                now = time.time()
                silence_duration = now - last_speech_time
                total_duration = now - recording_start_time

                if has_started_speaking and silence_duration > SILENCE_LIMIT_SECONDS:
                    self.logger.info(f"Silence detected ({silence_duration:.1f}s). Processing.")
                    self.stop_stt_listening()
                    self._process_stt(bytes(accumulated_audio))
                    accumulated_audio.clear()
                    has_started_speaking = False
                
                elif total_duration > MAX_RECORD_SECONDS:
                    self.logger.info("Max recording time reached. Processing.")
                    self.stop_stt_listening()
                    self._process_stt(bytes(accumulated_audio))
                    accumulated_audio.clear()
                    has_started_speaking = False

            else:
                if len(accumulated_audio) > 0:
                    accumulated_audio.clear()
                if not self._is_passive_waiting:
                    has_started_speaking = False
            
            time.sleep(0.05)

    def _process_wake_word(self, audio_bytes):
        audio_data = sr.AudioData(audio_bytes, SAMPLE_RATE, 2)
        try:
            text = self.recognizer.recognize_google(audio_data)
            if is_wake_phrase(text):
                try:
                    self.wakeHeard.emit()
                except RuntimeError: pass
        except sr.UnknownValueError: 
            pass
        except Exception as e: 
            self.logger.info(f"Error in wake word processing: {e}")

    def _process_stt(self, audio_bytes):
        self.logger.info("STT captured audio phrase, emitting for processing.")
        audio_data = sr.AudioData(audio_bytes, SAMPLE_RATE, 2)
        try:
            self.sttReady.emit(audio_data)
        except RuntimeError: pass

    def start_background_listener(self):
        if not self.audio_stream.isRunning():
            self.audio_stream.start()
        if not self.processing_thread.is_alive():
            self.processing_thread.start()

    def start_wake_word_listening(self):
        self.logger.info("Switching to WAKE WORD mode.")
        self._is_listening_for_stt = False
        self._is_listening_for_wake_word = True
        self._is_passive_waiting = False

    def stop_wake_word_listening(self):
        self._is_listening_for_wake_word = False

    def start_stt_listening(self):
        self.logger.info("Switching to STT mode.")
        self._is_listening_for_wake_word = False
        self._is_listening_for_stt = True
        self._is_passive_waiting = False

        # 1. Flag the loop to reset its internal timeout counters
        self._reset_stt_timers = True

        # 2. Ensure Mic is running (in case we interrupted TTS)
        if not self.audio_stream.isRunning():
            self.logger.info("Restarting audio stream for STT...")
            if self.audio_stream.isFinished():
                self.audio_stream = AudioStreamThread(MIC_DEVICE_INDEX, MIC_CHANNELS, SAMPLE_RATE)
                self.audio_stream.add_listener(self.audio_queue)
            self.audio_stream.start()
        # ----------------------

        # 1. Flag the loop to reset its internal timeout counters
        self._reset_stt_timers = True

        # 2. Ensure Mic is running (in case we interrupted TTS)
        if not self.audio_stream.isRunning():
            self.logger.info("Restarting audio stream for STT...")
            if self.audio_stream.isFinished():
                self.audio_stream = AudioStreamThread(MIC_DEVICE_INDEX, MIC_CHANNELS, SAMPLE_RATE)
                self.audio_stream.add_listener(self.audio_queue)
            self.audio_stream.start()
        # ----------------------

    def process_stt_buffer(self):
        if self._is_listening_for_stt:
            self.stop_stt_listening()
            self.stt_processing_event.set()

    def stop_stt_listening(self):
        if self._is_listening_for_stt:
            self.logger.info("STT listening stopped by request.")
        self._is_listening_for_stt = False

    def stop_all(self):
        self.logger.info("Stopping all audio processing.")
        self.audio_stream.stop()
        self.audio_stream.wait()
    
    def stop_outputs(self):
        for thread in tts_threads:
            thread.interrupted = True
            thread.speaker.stop()
            thread.exit()
            tts_threads.remove(thread)


class TTSThread(QThread):
    ttsReady = pyqtSignal()
    ttsFinished = pyqtSignal()

    def __init__(self, text: str, speaker: TTSSpeaker, parent=None):
        super().__init__(parent)
        self.speaker = speaker
        self.text = text
        self.interrupted = False
        self.logger = logging.getLogger("TTSThread") 

    def run(self):
        if USE_EDGE_TTS:
            self.logger.info(f"Speaking via Edge TTS: {self.text[:20]}...")
            path = "output.mp3"

            p = Process(
                target=self.speaker.synthesise_audio,
                args=(self.text, path)
            )
            p.start()
            p.join()

            self.ttsReady.emit()
            self.speaker.play_file_and_block(path)

            if not self.interrupted:
                self.ttsFinished.emit()

        else:
            import pyttsx3
            local_engine = pyttsx3.init()
            
            
            local_engine.say(self.text)
            try:
                local_engine.runAndWait()
            except Exception as e:
                self.logger.error(f"TTS Engine Error: {e}")

            if not self.interrupted:
                self.ttsFinished.emit()

            if not self.interrupted:
                self.ttsFinished.emit()

tts_threads: list[TTSThread] = []