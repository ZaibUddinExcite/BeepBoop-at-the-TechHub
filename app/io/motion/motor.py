# app/hardware/motor.py

import sys
from PyQt6.QtCore import pyqtSignal, QObject

# --- Graceful Hardware Check ---
# This block attempts to import the Raspberry Pi-specific GPIO libraries.
# If it fails (e.g., when running on a Windows/Mac PC for development),
# it sets MOTOR_AVAILABLE to False. The rest of the script uses this flag
# to avoid crashing the application if the hardware isn't present.
MOTOR_AVAILABLE = True
try:
    # Motor is the main class from the gpiozero library to control a motor driver.
    from gpiozero import Motor
    # LGPIOFactory is the new, required backend for controlling GPIO on the Raspberry Pi 5.
    from gpiozero.pins.lgpio import LGPIOFactory
except Exception:
    MOTOR_AVAILABLE = False
    Motor = None
    LGPIOFactory = None

# --- Hardware Pin Configuration (BCM numbering) ---
# These pins correspond to the connections between the Pi and the L298N motor driver.
LEFT_IN1, LEFT_IN2, LEFT_EN  = 17, 27, 22
RIGHT_IN1, RIGHT_IN2, RIGHT_EN = 23, 24, 25

# This setting controls whether the PWM speed signal is sent to the Enable pins.
# If you remove the jumpers on the L298N and connect them to the EN pins, set this to True.
USE_ENABLE_PINS = True

# --- Motor Speed and Behavior Constants ---
SPEED_DEFAULT = 0.5 # A good but stable default speed for movement.
SPEED_STEP = 0.05
MIN_SPEED = 0.05
MAX_SPEED = 1.00

class MotorController(QObject):
    """
    A Qt-based controller for the robot's two-wheel drive system.
    By inheriting from QObject, it can emit signals to communicate its
    state changes to the main UI thread safely.
    """
    # Signals that can be connected to UI elements or other logic.
    speedChanged = pyqtSignal(float)
    stateChanged = pyqtSignal(str)

    def __init__(self, parent=None, logging_handler=None):
        super().__init__(parent)
        self.logging_handler = logging_handler
        self.ok = MOTOR_AVAILABLE
        self._speed = SPEED_DEFAULT
        self._last_cmd = "stop"
        self._pin_factory = None
        self._left = None
        self._right = None

        if self.ok:
            try:
                # Initialize the pin factory for the Pi 5.
                self._pin_factory = LGPIOFactory()
                
                # Create Motor objects for the left and right wheels, passing in the
                # correct pins and enabling PWM (Pulse Width Modulation) for speed control.
                if USE_ENABLE_PINS:
                    self._left = Motor(forward=LEFT_IN1, backward=LEFT_IN2, enable=LEFT_EN,
                                       pwm=True, pin_factory=self._pin_factory)
                    self._right = Motor(forward=RIGHT_IN1, backward=RIGHT_IN2, enable=RIGHT_EN,
                                        pwm=True, pin_factory=self._pin_factory)
                else:
                    self._left = Motor(forward=LEFT_IN1, backward=LEFT_IN2,
                                       pwm=True, pin_factory=self._pin_factory)
                    self._right = Motor(forward=RIGHT_IN1, backward=RIGHT_IN2,
                                        pwm=True, pin_factory=self._pin_factory)
                # Ensure motors are stopped on startup.
                self.stop()
            except Exception as e:
                # If anything goes wrong (e.g., lgpio daemon not running),
                # disable the controller gracefully.
                print(f"[Motor] Initialization Failed: {e}", file=sys.stderr)
                self.ok = False

    @property
    def speed(self) -> float:
        """A property to get the current motor speed."""
        return self._speed

    def set_speed(self, v: float):
        """Sets the motor speed, clamping it between MIN and MAX values."""
        v = max(MIN_SPEED, min(MAX_SPEED, v))
        self._speed = v
        self.speedChanged.emit(self._speed)

    # --- Core Movement Commands ---

    def stop(self):
        """Stops both motors."""
        if self.logging_handler:
            self.logging_handler.log_event("motor_activation", "stop")

        if self.ok:
            self._left.stop()
            self._right.stop()
        self._last_cmd = "stop"
        self.stateChanged.emit("Stopped")

    def forward(self):
        """Drives both motors forward at the current speed."""
        if self.logging_handler:
            self.logging_handler.log_event("motor_activation", "forward")

        if not self.ok: return
        self._left.forward(self._speed)
        self._right.forward(self._speed)
        self._last_cmd = "fwd"
        self.stateChanged.emit("Forward")

    def backward(self):
        """Drives both motors backward at the current speed."""
        if self.logging_handler:
            self.logging_handler.log_event("motor_activation", "backward")

        if not self.ok: return
        self._left.backward(self._speed)
        self._right.backward(self._speed)
        self._last_cmd = "back"
        self.stateChanged.emit("Backward")

    def rotate_left(self):
        """Rotates the robot left on the spot."""
        if self.logging_handler:
            self.logging_handler.log_event("motor_activation", "rotate_left")

        if not self.ok: return
        self._left.backward(self._speed)
        self._right.forward(self._speed)
        self._last_cmd = "left"
        self.stateChanged.emit("Rotate Left")

    def rotate_right(self):
        """Rotates the robot right on the spot."""
        if self.logging_handler:
            self.logging_handler.log_event("motor_activation", "rotate_right")

        if not self.ok: return
        self._left.forward(self._speed)
        self._right.backward(self._speed)
        self._last_cmd = "right"
        self.stateChanged.emit("Rotate Right")
