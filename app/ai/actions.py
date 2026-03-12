# Intent Classification Pipeline here
# e.g. BeepBoop could you do a dance for me -> does dance

import logging
from PyQt6.QtCore import QTimer
from app.system.sm import Expression
from app.system.settings import HOME_TESTING
import logging

class IntentPipeline:
    """
    A lightweight intent classifier.
    Contains the registry of skills and the logic to execute them.
    """
    def __init__(self, controller):
        self.logger = logging.getLogger("SkillsManager")
        self.controller = controller
        self.skills = []
        
        # Automatically register skills on startup
        self._register_internal_skills()

    def register_skill(self, name: str, action):
        """
        Registers a new skill pattern.
        """
        self.skills.append({
            "name": name,
            "action": action
        })

    # ---------------------------------------------------------
    # INTERNAL SKILL REGISTRY
    # ---------------------------------------------------------
    def _register_internal_skills(self):
        """
        Define your specific robot skills here.
        """

        if not HOME_TESTING:
            self.register_skill(
                name="Dance",
                action=self._skill_dance
            )

        if not HOME_TESTING:
            self.register_skill(
                name="ArmRaise",
                action=self._skill_raise_arms
            )

        self.register_skill(
            name="BookRoom",
            action=self._skill_book_room
        )

    # ---------------------------------------------------------
    # SKILL IMPLEMENTATIONS
    # ---------------------------------------------------------
    
    def _skill_raise_arms(self, text):
        if HOME_TESTING:
            return
        
        self.controller.speak("Yay!", expr=Expression.TALKING)
        QTimer.singleShot(1000, self.controller.servo.arms_forward)

    def _skill_dance(self, text):
        if HOME_TESTING:
            return
        
        self.controller.speak("Dancing now!", expr=Expression.TALKING)
        QTimer.singleShot(2000, self.controller.movement.dance.start_dance)

    def _skill_book_room(self, text):
        self.controller.speak(
            "I can help with that. Connecting to the booking system...", 
            expr=Expression.THINKING
        )
        # Future: self.controller.window.open_booking_overlay()