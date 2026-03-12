import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

class Config:
    """Central configuration class for the Robot Brain project."""

    GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
    ENV = os.getenv("ENV", "development")
    LOG_LEVEL = os.getenv("LOG_LEVEL", "debug")
    APP_NAME = os.getenv("APP_NAME", "GDP_Robot_Brain")
    USER_AGENT = os.getenv("USER_AGENT", "BeepBoop Bot")

    RETRIEVAL_TOP_K = int(os.getenv("RETRIEVAL_TOP_K", "1"))

    @classmethod
    def show_summary(cls):
        """Prints a quick config summary (for debugging only)."""
        print(f"🔧 {cls.APP_NAME} running in {cls.ENV} mode (log: {cls.LOG_LEVEL})")
        print(f"✅ Gemini key loaded: {'Yes' if cls.GOOGLE_API_KEY else 'No'}")
        print(f"🔎 Retrieval top-k: {cls.RETRIEVAL_TOP_K}")

# Optional quick test
if __name__ == "__main__":
    Config.show_summary()