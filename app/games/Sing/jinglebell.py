# app/games/Sing/jinglebell.py

from pathlib import Path

from PyQt6.QtCore import QThread

from app.system.settings import EDGE_TTS_VOICE, EDGE_TTS_RATE, EDGE_TTS_PITCH
from app.io.audio.tts import TTSSpeaker  # same import style as AudioController


class JingleBellSinger(QThread):
    """
    QThread that makes BeepBoop 'sing' Jingle Bells using Edge TTS.

    NOTE:
        edge-tts no longer supports custom SSML with multiple <prosody> tags,
        so we use normal text here. The "singing" feel comes from the
        voice + rate/pitch settings in EDGE_TTS_*.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        # Re-use the same voice / rate / pitch as the rest of BeepBoop
        self.speaker = TTSSpeaker(
            EDGE_TTS_VOICE,
            EDGE_TTS_RATE,
            EDGE_TTS_PITCH,
        )
        self.stop = False

    def build_lyrics_text(self) -> str:
        """
        Return a plain-text Jingle Bells chorus.

        You can tweak punctuation and spacing to change rhythm slightly.
        """
        return (
            "Jingle bells, jingle bells, jingle all the way. "
            "Oh, what fun it is to ride in a one horse open sleigh. Hey! "
            "Jingle bells, jingle bells, jingle all the way. "
            "Oh, what fun it is to ride in a one horse open sleigh!"
        )

    def run(self):
        # Build plain lyrics text (no SSML)
        text = self.build_lyrics_text()

        # Put the temp file next to this script so the path is predictable
        base_dir = Path(__file__).resolve().parent
        tmp_path = base_dir / "jingle_bells_beepboop.mp3"

        try:
            # Create the audio file from text
            self.speaker.logger.info(f"JingleBellSinger: starting synthesis to {tmp_path}")
            # ssml=False → normal text mode
            self.speaker.synthesise_audio(text, str(tmp_path), ssml=False)

            # If synthesis failed, the file will not exist
            if not tmp_path.exists():
                self.speaker.logger.error(f"JingleBellSinger: TTS file was not created: {tmp_path}")
                return

            # Play and block until finished
            self.speaker.logger.info(f"JingleBellSinger: playing {tmp_path}")
            self.speaker.play_file(str(tmp_path))
            #time.sleep(0.5)
            
            while not self.stop and self.speaker.busy():
                self.msleep(100)

        finally:
            try:
                self.speaker.stop()
                if tmp_path.exists():
                    tmp_path.unlink()
                    self.speaker.logger.info("JingleBellSinger: temp file removed.")
            except Exception as e:
                self.speaker.logger.error(f"JingleBellSinger: failed to remove temp file: {e}")

