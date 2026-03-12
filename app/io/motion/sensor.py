#!/usr/bin/env python3

from PyQt6.QtCore import QThread, pyqtSignal
from gpiozero import DistanceSensor
import time

"""
Motion Detection handled by the ultrasonic sensor.
If you wave infront the US sensor it will wake BeepBoop up!
ECHO - 6
TRIGGER - 5
"""
class MotionDetectorThread(QThread):
    motionDetected = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)

        self.sensor = DistanceSensor(echo=6, trigger=5, max_distance=3.0)
        
        # Detection Settings
        # Adjusted to debounce the sensor (prevent continuous triggering)
        self.PROXIMITY_THRESHOLD_CM = 10
        self.is_near = False
        self.COOLDOWN_SECONDS = 5.0
        self.last_trigger_time = 0

        # Thread control flag
        self._is_running = False
        print("HC-SR04 (QThread) proximity detector initialized.")

    def run(self):
        """This method will be executed in the new thread."""
        self._is_running = True
        print("Proximity detector thread started.")

        while self._is_running:
            d_meters = self.sensor.distance
            d_cm = round(d_meters * 100, 2)

            if d_cm <= 0 or d_cm > 300:
                time.sleep(0.1)
                continue

            current_time = time.time()
            
            # 1. Check if an object is within the desired proximity.
            if d_cm < self.PROXIMITY_THRESHOLD_CM:
                # 2. Only trigger if it's a NEW entry and the cooldown period has passed.
                if not self.is_near and (current_time - self.last_trigger_time) > self.COOLDOWN_SECONDS:
                    print(f"Distance: {d_cm} cm   ---> PROXIMITY DETECTED!")
                    self.motionDetected.emit()
                    # 3. Update the state and the last trigger time to start the cooldown.
                    self.is_near = True
                    self.last_trigger_time = current_time
            else:
                # 4. If the object is no longer close, reset the 'is_near' state.
                # This allows for a new detection once the cooldown has passed.
                self.is_near = False

            time.sleep(0.05)
        
        print("Proximity detector thread finished.")

    def stop(self):
        """Signals the thread to stop running and waits for a max of 1 second."""
        print("Stopping proximity detector thread...")
        self._is_running = False
        
        # wait 1 second for thread to finish
        # if it times out we forcefully terminate
        if not self.wait(1000):
            print("[WARNING] Proximity detector thread did not exit cleanly. Forcing termination.")
            self.terminate()