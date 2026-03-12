import os
import sys
from pathlib import Path
from dotenv import load_dotenv

settings_path = Path(os.path.abspath(__file__))

ROOT_DIR = settings_path.parent.parent.parent.absolute()
RES_DIR = ROOT_DIR / "res"
TEMP_DIR = ROOT_DIR / "temp"
DB_DIR = RES_DIR / "chroma_beepboop_db"
FILES_DB = RES_DIR / "files.db"

APP_TITLE = "BeepBoop UI (RPi5)"
USE_EDGE_TTS = True
EDGE_TTS_VOICE = "en-US-AnaNeural"
EDGE_TTS_RATE = "+5%"
EDGE_TTS_PITCH = "+0Hz"
INACTIVITY_MS = 5 * 60 * 1000
INTRO_TEXT = "Hi, how may BeepBoop help you."

# needed for audio
SILENCE_LIMIT_SECONDS = 1.5
SPEECH_THRESHOLD = 1300 
MAX_RECORD_SECONDS = 15.0

DEVELOPER_MODE = False
RECORDING_ACTIVE = False

try:
    load_dotenv()
except Exception:
    print("Could not load environment variables - ensure .env file is in root directory and correctly setup.")
    sys.exit(1)

HOME_TESTING = os.environ.get("HOME_TESTING", "False") == "True"
