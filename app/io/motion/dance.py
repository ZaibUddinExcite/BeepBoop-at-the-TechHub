from PyQt6.QtCore import QObject, QTimer
import logging

class DanceChoreographer(QObject):
    def __init__(self, motor_controller, servo_controller, parent=None):
        super().__init__(parent)
        self.logger = logging.getLogger("DanceChoreographer")
        self.motor = motor_controller
        self.servo = servo_controller
        
        self._steps = []
        self._current_step_index = 0
        
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._execute_next_step)

    def start_dance(self):
        # HAHAHAHAHA
        self.logger.info("Starting Dance Routine")
        self.stop_dance()

        if not self.motor or not self.motor.ok or not self.servo or not self.servo.ok:
            self.logger.warning("Cannot dance: Hardware unavailable")
            return

        # --- THE DANCE SEQUENCE ---
        self._steps = [
            (self.motor.rotate_left, 150),
            (self.servo.arms_forward, 320),
            (self.servo.arms_back, 300),
            (self.motor.rotate_right, 100),
            (self.servo.arms_forward, 300),
            (self.motor.stop, 150),
            (self.servo.arms_back, 300),

            (self.motor.rotate_left, 150),
            (self.servo.arms_forward, 320),
            (self.servo.arms_back, 300),
            (self.motor.rotate_right, 100),
            (self.servo.arms_forward, 300),
            (self.motor.stop, 150),
            (self.servo.arms_back, 300),

            (self.motor.rotate_left, 150),
            (self.servo.arms_forward, 320),
            (self.servo.arms_back, 300),
            (self.motor.rotate_right, 100),
            (self.servo.arms_forward, 300),
            (self.motor.stop, 150),
            (self.servo.arms_back, 300),

            (self.stop_all, 0)
        ]

        self._current_step_index = 0
        self._execute_next_step()

    def _execute_next_step(self):
        """Executes the current step and schedules the next one."""
        if self._current_step_index >= len(self._steps):
            self.logger.info("Dance finished.")
            self.stop_all()
            return

        # Unpack step: (Function_to_run, Duration_to_wait)
        action_func, duration_ms = self._steps[self._current_step_index]
        
        # Run the hardware command
        if action_func:
            action_func()

        self._current_step_index += 1

        # Schedule the next step after 'duration_ms'
        self._timer.start(duration_ms)

    def stop_dance(self):
        """Interrupts the dance immediately."""
        self._timer.stop()
        self._steps = []
        self.stop_all()

    def stop_all(self):
        if self.motor and self.motor.ok:
            self.motor.stop()
        if self.servo and self.servo.ok:
            self.servo.stop_arm_wave()
            self.servo.arms_back()