import logging
from PyQt6 import QtCore
from app.ai.llm import BeepBoopLLM

# connects ui to llm
class Prompt(QtCore.QThread):
    finishedResult = QtCore.pyqtSignal(str, str, str,float)
    failed = QtCore.pyqtSignal(str)

    # finishedResult signal now includes the start_time of the request,
    # allowing the controller to calculate the total LLM latency.
    #finishedResult = QtCore.pyqtSignal(str, str, str,float)
    #failed = QtCore.pyqtSignal(str)

    def __init__(self, llm_instance: BeepBoopLLM, prompt: str, start_time: float, parent=None):
        super().__init__(parent)
        self.llm = llm_instance
        self.prompt = prompt.strip()
        self.start_time = start_time

    def run(self):
        if not self.prompt:
            self.failed.emit("Empty user prompt.")
            return

        try:
            logging.debug("Prompt thread: Invoking LLM...")

            raw_reply = self.llm.invoke(self.prompt)
            logging.debug(f"Prompt thread: LLM invocation finished. Raw type: {type(raw_reply)}")

            emotion, action, answer = self._parse_llm_response(raw_reply)

            self.finishedResult.emit(answer, emotion, action, self.start_time)

        except Exception as e:
            logging.error(f"LLM failed with exception: {e}")
            self.failed.emit(f"LLM failed with exception: {e}")

            
    @staticmethod
    def _parse_llm_response(text: str) -> tuple[str, str, str]:
        """
        Parses:
            Emotion: [Happy/Sad]
            Action: [Dance/Stop/etc]
            Answer: [Text]
        """
        if not text:
            return "Happy", "None", ""

        emotion = "Happy"
        action = "None"
        answer_lines = []

        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        
        for ln in lines:
            lower = ln.lower()
            
            if lower.startswith("emotion:"):
                val = ln.split(":", 1)[1].strip()
                emotion = "Sad" if "sad" in val.lower() else "Happy"
            
            elif lower.startswith("action:"):
                val = ln.split(":", 1)[1].strip()
                # Remove trailing periods (e.g. "Dance.") -> "Dance"
                action = val.replace(".", "").strip()
            
            elif lower.startswith("answer:"):
                answer_lines.append(ln.split(":", 1)[1].strip())
            
            else:
                if answer_lines:
                    answer_lines.append(ln)

        if not answer_lines:
            # Fallback if specific formatting is missing
            return emotion, action, text.strip()

        return emotion, action, "\n".join(answer_lines).strip()
