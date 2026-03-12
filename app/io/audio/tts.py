import edge_tts
import pyttsx3
from pygame import mixer
import asyncio
import logging
import re
import os

class TTSSpeaker():
    def __init__(self, voice: str, rate: str, pitch: str):
        self.voice = voice
        self.rate = rate
        self.pitch = pitch
        self.edge_used = edge_tts is not None
        self.logger = logging.getLogger("TTS")
        
        # High Quality Audio Init
        if not mixer.get_init():
            try:
                mixer.init(frequency=24000, size=-16, channels=1, buffer=4096)
            except Exception as e:
                self.logger.error(f"Failed to init mixer with HQ settings, falling back: {e}")
                mixer.init()

    def _clean_text(self, text: str) -> str:
        """
        Text Pre-processing.
        Removes markdown, asterisks, and excessive whitespace which cause 
        unnatural pauses or weird pronunciation.
        WARNING: Do NOT use this on SSML!
        """
        # Remove actions between asterisks like *waves* or *beeps*
        text = re.sub(r'\*.*?\*', '', text)
        # Remove markdown bold/italics
        text = text.replace('*', '').replace('#', '')
        # Collapse multiple spaces into one
        text = re.sub(r'\s+', ' ', text).strip()
        return text

    def busy(self) -> bool:
        return mixer.music.get_busy()

    def synthesise_audio(self, text: str, path: str, ssml: bool = False):
        """
        Creates an mp3 file of the audio and saves it to the output path.

        Args:
            text: 
                - Normal mode (ssml=False): plain text that will be cleaned.
                - SSML mode (ssml=True): full <speak>...</speak> document. 
                  It will NOT be modified.
            path: output .mp3 path
            ssml: if True, send the string as SSML (as raw text) to Edge TTS.
        """
        if ssml:
            # SSML document – do NOT clean or modify
            raw_input = text
            if not raw_input or not raw_input.strip():
                self.logger.warning("TTS received empty SSML.")
                return
        else:
            # Normal text – safe to clean
            raw_input = self._clean_text(text)
            if not raw_input:
                self.logger.warning("TTS received empty text after cleaning.")
                return

        try:
            async def do_synthesis():
                # For edge_tts, SSML is just passed as the text argument.

                self.logger.info(f"Synthesising TTS to {path} (ssml={ssml})...")

                communicate = edge_tts.Communicate(
                    raw_input,          # text or SSML
                    self.voice,
                    rate=self.rate,
                    pitch=self.pitch,
                )
                await communicate.save(path)

                self.logger.info(f"TTS synthesis finished: {path}")

            asyncio.run(do_synthesis())

        except Exception as e:
            self.logger.error(f"[TTS Synthesis Error] {e}")

    def play_file(self, path: str):
        """Non-blocking play."""
        if not os.path.exists(path):
            self.logger.error(f"Audio file not found: {path}")
            return

        self.logger.info(f"Playing sound from {path}...")
        try:
            mixer.music.load(path)
            mixer.music.play()
        except Exception as e:
            self.logger.error(f"Error playing file: {e}")
    
    def play_file_and_block(self, path: str):
        """Blocking play - waits until audio finishes."""
        if not os.path.exists(path):
            self.logger.error(f"Audio file not found: {path}")
            return

        self.logger.info(f"Playing sound from {path}...")
        try:
            mixer.music.load(path)
            mixer.music.play()
            while mixer.music.get_busy():
                continue
            self.logger.debug("Playing finished.")
        except Exception as e:
            self.logger.error(f"Error playing file: {e}")

    def pytts_speak(self, text: str):
        """Fallback offline TTS."""
        clean_text = self._clean_text(text)
        try:
            engine = pyttsx3.init()
            engine.setProperty('rate', 150) 
            engine.say(clean_text)
            engine.runAndWait()
        except Exception as e:
            self.logger.error(f"PyTTS Error: {e}")
    
    def stop(self):
        """Stops playback immediately."""
        mixer.music.stop()
