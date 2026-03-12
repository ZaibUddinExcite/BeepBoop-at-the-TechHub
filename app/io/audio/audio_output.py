# app/io/audio_output.py

import queue
import sounddevice as sd
from PyQt6.QtCore import QThread, pyqtSignal

class AudioOutputThread(QThread):
    """
    An immortal thread that continuously plays audio chunks from a queue.
    This is the "Consumer" in our robust producer-consumer model.
    """
    playbackFinished = pyqtSignal()

    def __init__(self, samplerate=24000, channels=1, parent=None):
        super().__init__(parent)
        self.samplerate = samplerate
        self.channels = channels
        self.audio_queue = queue.Queue()
        self._is_running = True
        self._is_playing = False

    def play_chunk(self, chunk):
        """Adds a raw audio chunk to the playback queue."""
        self.audio_queue.put(chunk)
        self._is_playing = True

    def stop(self):
        """Signals the thread to stop running."""
        self._is_running = False
        self.audio_queue.put(None) # Sentinel to unblock the loop

    def run(self):
        """
        The main loop that pulls audio from the queue and sends it to the speaker.
        """
        stream = sd.OutputStream(
            samplerate=self.samplerate,
            channels=self.channels,
            dtype='int16' # Edge-TTS provides 16-bit audio
        )
        stream.start()

        while self._is_running:
            try:
                # This call blocks until an item is in the queue
                chunk = self.audio_queue.get()
                
                if chunk is None: # Sentinel value means stop
                    break
                
                # This call blocks until the chunk is done playing
                stream.write(chunk)
                
            except queue.Empty:
                continue
            except Exception as e:
                print(f"[AudioOutput] Error during playback: {e}")

        stream.stop()
        stream.close()
        print("[AudioOutput] Playback thread finished.")