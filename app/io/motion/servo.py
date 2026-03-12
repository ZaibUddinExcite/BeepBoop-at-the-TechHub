#!/usr/bin/env python3

from app.io.pca9685_driver.device import Device, DeviceException
from PyQt6.QtCore import QObject, QTimer

# --- Configuration Constants ---
I2C_ADDRESS = 0x40
I2C_BUS_NUM = 1
SERVO_FREQUENCY = 50

# --- Servo Channel Assignments ---
LEFT_ARM_CHANNEL = 0
RIGHT_ARM_CHANNEL = 1

# SERVO VALUES
LEFT_ARM_FORWARD = 100
LEFT_ARM_BACK = 200
RIGHT_ARM_FORWARD = 550
RIGHT_ARM_BACK = 470  

# how long beepboop shall wave for.
WAVE_SPEED_MS = 500

class ServoController(QObject):
    """A controller for managing arm gestures"""
    def __init__(self, parent=None, logging_handler=None):
        super().__init__(parent)
        self.logging_handler = logging_handler
        self.ok = False
        self.wave_state_is_forward = True

        # Internal timer for animation
        self._animation_timer = QTimer(self)
        self._animation_timer.setInterval(WAVE_SPEED_MS)
        self._animation_timer.timeout.connect(self._animate_wave_step)
        try:
            self.pca = Device(I2C_ADDRESS, bus_number=I2C_BUS_NUM)
            self.pca.set_pwm_frequency(SERVO_FREQUENCY)
            self.ok = True
            print("ServoController initialized successfully.")
            self.arms_back() # Start with arms in a resting state
        except (DeviceException, FileNotFoundError, IOError) as e:
            print(f"[ERROR] Could not initialize ServoController: {e}")
            print("[ERROR] Servo gestures will be disabled.")
            self.pca = None

    def _set_servo_pulse(self, channel, pulse):
        """Private helper to safely set a servo's pulse."""
        if self.logging_handler:
            self.logging_handler.log_event("servo_activation", f"channel={channel}, pulse={pulse}")

        if not self.ok:
            return
        try:
            self.pca.set_pwm(channel, int(pulse))
        except Exception as e:
            print(f"[Servo Error] Failed to set pulse: {e}")
    def arms_forward(self):
        """Move both arms to a down, resting position."""
        self._set_servo_pulse(LEFT_ARM_CHANNEL, LEFT_ARM_FORWARD)
        self._set_servo_pulse(RIGHT_ARM_CHANNEL, RIGHT_ARM_FORWARD)
    
    def left_arm_forward(self):
        self._set_servo_pulse(LEFT_ARM_CHANNEL, LEFT_ARM_FORWARD)
    def left_arm_back(self):
        self._set_servo_pulse(LEFT_ARM_CHANNEL, LEFT_ARM_BACK)

    def right_arm_forward(self):
        self._set_servo_pulse(RIGHT_ARM_CHANNEL, RIGHT_ARM_FORWARD)
    def right_arm_back(self):
        self._set_servo_pulse(RIGHT_ARM_CHANNEL, RIGHT_ARM_BACK)
    

    def arms_back(self):
        """Move both arms to a down, resting position."""
        self._set_servo_pulse(LEFT_ARM_CHANNEL, LEFT_ARM_BACK)
        self._set_servo_pulse(RIGHT_ARM_CHANNEL, RIGHT_ARM_BACK)

    def start_arm_wave(self):
        """Starts the arm wave animation."""
        if not self.ok:
            return
        if not self._animation_timer.isActive():
            self._animation_timer.start()
            # Run one step immediately so we don't wait 600ms for the first move
            self._animate_wave_step()

    def stop_arm_wave(self):
        """Stops the animation timer."""
        if self._animation_timer.isActive():
            self._animation_timer.stop()

    def _animate_wave_step(self):
        """Performs one step of the wave animation (Called by QTimer)."""
        if self.wave_state_is_forward:
            self.arms_back()
        else:
            self.arms_forward()
        
        # Flip state
        self.wave_state_is_forward = not self.wave_state_is_forward