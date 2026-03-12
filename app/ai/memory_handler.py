"""
memory_handler.py
-----------------
Handles short-term conversational memory for BeepBoop's LLM system.

This module stores a limited number of recent user–assistant exchanges,
allowing the robot to maintain context across multi-turn dialogues.
"""



class MemoryHandler:
    """
    A lightweight, session-based memory handler that maintains
    short-term conversational context for the robot.
    """

    def __init__(self, max_turns: int = 10):
        """
        Initialise the memory handler.

        :param max_turns: Maximum number of conversation turns to store.
        """
        self.max_turns = max_turns
        self.memory: list[dict[str, str]] = []

    def add_turn(self, sender: str, message: str) -> None:
        """
        Add a new conversation turn (user + robot message) to memory.
        """
        self.memory.append({"sender": sender, "text": message})
        if len(self.memory) > self.max_turns:
            self.memory.pop(0)  # Remove the oldest if exceeding limit


    def get_context_summary(self) -> str:
        """
        Returns a concise summary string of recent exchanges,
        formatted for use in LLM prompts.
        """
        if not self.memory:
            return ""

        context_lines = []
        for turn in self.memory:
            context_lines.append(f'{turn.get("sender")}: {turn.get("text")}')

        return "\n".join(context_lines)

    def clear(self) -> None:
        """Clears all stored conversation history."""
        self.memory.clear()
