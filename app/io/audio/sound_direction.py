#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ReSpeaker 4-Mic Array DOA reader integrated with Qt thread.

"""

import struct
import usb.core
import usb.util

from PyQt6 import QtCore


class ReSpeakerDOA:
    """
    Lightweight DOA reader for ReSpeaker USB 4 Mic Array (UAC1.0).

    This talks directly to the device via a vendor control transfer,
    equivalent to the DOAANGLE access in the original tuning.py / DOA_test.py.
    """

    # Vendor and product IDs for the ReSpeaker USB 4 Mic Array (UAC1.0)
    VID = 0x2886
    PID = 0x0018

    # DOAANGLE parameter info from the original tuning table:
    # 'DOAANGLE': (21, 0, 'int', 359, 0, 'ro', ...)
    DOA_ID = 21
    DOA_OFFSET = 0
    TIMEOUT = 100000  # microseconds

    def __init__(self, dev=None):
        """
        dev: optional usb.core.Device. If None, auto-find it.
        """
        if dev is None:
            dev = usb.core.find(idVendor=self.VID, idProduct=self.PID)

        if dev is None:
            raise RuntimeError(
                "ReSpeaker USB 4 Mic Array not found "
                f"(VID=0x{self.VID:04X}, PID=0x{self.PID:04X}). "
                "Check the USB connection."
            )

        self.dev = dev

    def _read_doaangle_raw(self) -> int:
        """
        Low-level read of DOAANGLE via vendor control transfer.

        Returns the raw integer DOA value (0..359).
        """
        # cmd byte:
        #   base: 0x80 | offset
        #   +0x40 if type is int
        cmd = 0x80 | self.DOA_OFFSET
        cmd |= 0x40  # int type

        # length: 8 bytes (two 4-byte ints)
        length = 8

        response = self.dev.ctrl_transfer(
            usb.util.CTRL_IN
            | usb.util.CTRL_TYPE_VENDOR
            | usb.util.CTRL_RECIPIENT_DEVICE,
            0,              # bRequest
            cmd,            # wValue
            self.DOA_ID,    # wIndex
            length,
            self.TIMEOUT,
        )

        # response is an array of bytes; convert to bytes then unpack
        v0, v1 = struct.unpack(b"ii", response.tobytes())
        # For DOAANGLE, the first int is the angle
        return v0

    def get_direction(self):
        """
        Return the DOA angle (0..359) as an int, or None if it fails.
        """
        try:
            angle = self._read_doaangle_raw()
        except Exception:
            return None

        if 0 <= angle <= 359:
            return self.flipAngle(angle)
        return None
    
    def flipAngle(self, angle_raw: int):
        """
        We want 0 degrees to measure the front of our robot.
        0 (back) -> 180
        180 (front) -> 0
        """
        angle_flipped = (angle_raw + 180) % 360
        # 360 - angle_flipped to measure clockwise
        return 360 - angle_flipped

    @property
    def direction(self):
        """Property alias for get_direction()."""
        return self.get_direction()

    def close(self):
        """Release USB resources."""
        usb.util.dispose_resources(self.dev)


class SoundDirectionThread(QtCore.QThread):
    """
    Qt thread that continuously polls the ReSpeaker DOA and emits the angle.

    Signals
    -------
    angleChanged(int) : emitted whenever a valid angle is read
    error(str)        : emitted if the device cannot be initialised
    """

    angleChanged = QtCore.pyqtSignal(int)
    error = QtCore.pyqtSignal(str)

    def __init__(self, parent=None, poll_interval: float = 0.5):
        super().__init__(parent)
        self._poll_interval_ms = int(max(poll_interval, 0.05) * 1000)
        self._running = False
        self._doa = None

    def run(self):
        # Initialise the ReSpeaker device
        try:
            self._doa = ReSpeakerDOA()
        except RuntimeError as e:
            # Let the GUI know we failed and exit the thread
            self.error.emit(str(e))
            return

        self._running = True
        try:
            while self._running:
                angle = self._doa.get_direction()
                if angle is not None:
                    self.angleChanged.emit(angle)
                self.msleep(self._poll_interval_ms)
        finally:
            if self._doa is not None:
                self._doa.close()

    def stop(self):
        """Request the thread to stop."""
        self._running = False
    
