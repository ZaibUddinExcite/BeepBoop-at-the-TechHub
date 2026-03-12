from PyQt6.QtCore import QObject, QTimer
from app.system.sm import Expression
from app.io.motion.dance import DanceChoreographer
import logging

class Movement(QObject):
    """
    Translates current state into corresponding physical movement
    """
    def __init__(self, motor_controller, servo_controller, parent=None):
        super().__init__(parent)
        self.logger = logging.getLogger("Movement")
        
        self.motor = motor_controller
        self.servo = servo_controller
        self.dance = DanceChoreographer(motor_controller=motor_controller, servo_controller=servo_controller)

        # timer to automatically stop motor movements
        self._motor_stop_timer = QTimer(self)
        self._motor_stop_timer.setSingleShot(True)
        self._motor_stop_timer.timeout.connect(self._stop_motors)

        self.MOVEMENT_DURATION_MS = 150

    def handle_expression(self, expr: Expression):
        """
        Reacts to a change in expression.
        """
        # 1. Always reset state when expression changes
        self._stop_motors()
        self._stop_servos()

        self.logger.debug(f"Reacting to expression: {expr}")

        # handle motor reactions
        if self.motor and self.motor.ok:
            if expr == Expression.THINKING:
                # rotate slightly to ponder
                self.motor.rotate_left()
                self._motor_stop_timer.start(self.MOVEMENT_DURATION_MS)

            elif expr == Expression.TALKING:
                # speak to the people !!
                self.inchForward()

            elif expr == Expression.ERROR or expr == Expression.RECOVERY:
                self.inchBackward()

        # servos
        if self.servo and self.servo.ok:
            if expr == Expression.THINKING:
                self.servo.left_arm_forward()
            elif expr == Expression.TALKING:
                self.servo.left_arm_back()
                self.servo.right_arm_forward()

            else:
                self.servo.arms_back()

    def _stop_motors(self):
        if self.motor and self.motor.ok:
            self.motor.stop()

    def _stop_servos(self):
        if self.servo and self.servo.ok:
            self.servo.arms_back()
    
    def inchForward(self):
        self.motor.forward()
        self._motor_stop_timer.start(self.MOVEMENT_DURATION_MS)

    def inchBackward(self):
        self.motor.backward()
        self._motor_stop_timer.start(self.MOVEMENT_DURATION_MS)

