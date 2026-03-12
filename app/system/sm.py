from enum import Enum

class Expression(str, Enum):
    IDLE, LISTENING, THINKING = "Idle", "Listening", "Thinking"
    TALKING, SLEEP, ERROR, RECOVERY = "Talking", "Sleep", "Error", "Recover"
