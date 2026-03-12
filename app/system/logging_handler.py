# app/system/logging_handler.py
#
# Purpose:
# Provides a centralized, robust mechanism for collecting objective metric data
# during controlled interactions, as required by the study's ethics application.
# This handler ensures that all study-specific data is stored in a structured,
# anonymized, and easily analyzable format.

import os
import json
import csv
from datetime import datetime
from pathlib import Path

class LoggingHandler:
    """
    Manages data recording for controlled study sessions.

    Key Responsibilities:
      - Session Control: Creates a unique, timestamped directory for each
        participant's data, ensuring clean separation and anonymity.
      - Transcript Logging: Captures the full conversation between the user
        and the robot, saving it in a structured JSON format.
      - Performance Metrics: Records key performance indicators, such as LLM
        response latency, to a CSV file for straightforward analysis.
    """

    def __init__(self, base_log_dir="logs"):
        self.base_log_dir = Path(base_log_dir)
        self.recording_active = False
        self.session_id = None
        self.session_dir = None
        self.transcript_path = None
        self.performance_path = None
        self._transcript_data = []
        self._performance_file = None
        self._csv_writer = None

        # The base log directory is created on initialization to ensure it's
        # always available for new session recordings.
        self.base_log_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _recording_enabled_from_settings() -> bool:
        try:
            from app.system.settings import RECORDING_ACTIVE
        except BaseException:
            return False
        return bool(RECORDING_ACTIVE)

    def start_recording(self):
        """
        Starts a new recording session.

        This is the entry point for an investigator-led study interaction.
        It generates a unique directory based on the current timestamp, which
        serves as the anonymous identifier for the session's data logs.
        """
        if not self._recording_enabled_from_settings():
            print("[LoggingHandler] Recording is disabled via settings (RECORDING_ACTIVE=False).")
            return

        if self.recording_active:
            print("[LoggingHandler] Warning: A recording is already active. Please stop it before starting a new one.")
            return

        timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        self.session_id = f"session_{timestamp}"
        self.session_dir = self.base_log_dir / self.session_id
        self.session_dir.mkdir(parents=True, exist_ok=True)

        self.transcript_path = self.session_dir / "transcript.json"
        self.performance_path = self.session_dir / "performance.csv"
        
        self._transcript_data = []

        # The performance CSV file is opened and the header is written immediately.
        # This ensures the file is correctly formatted even if the session ends
        # with no performance data recorded.
        try:
            self._performance_file = open(self.performance_path, 'w', newline='', encoding='utf-8')
            self._csv_writer = csv.writer(self._performance_file)
            self._csv_writer.writerow(["timestamp", "event_type", "details"])
            self._performance_file.flush()
        except IOError as e:
            print(f"[LoggingHandler] Error: Could not open performance file for writing: {e}")
            return

        self.recording_active = True
        print(f"[LoggingHandler] Started new recording session: {self.session_id}")

    def stop_recording(self):
        """
        Stops the current recording session and finalizes all log files.
        """
        if not self.recording_active:
            return

        self._save_transcript()

        if self._performance_file:
            try:
                self._performance_file.close()
            except IOError as e:
                print(f"[LoggingHandler] Error: Could not close performance file: {e}")

        print(f"[LoggingHandler] Stopped recording session: {self.session_id}")
        self.recording_active = False
        self.session_id = None
        self._performance_file = None
        self._csv_writer = None

    def log_interaction(self, sender: str, text: str):
        """
        Logs a single turn of a conversation (one utterance from user or robot).
        """
        if not self.recording_active:
            return

        interaction = {
            "timestamp": datetime.now().isoformat(),
            "sender": sender,
            "text": text
        }
        self._transcript_data.append(interaction)
        # The transcript is saved after every interaction. This provides data
        # resilience, ensuring that conversation data is not lost if the
        # application closes unexpectedly.
        self._save_transcript()

    def log_event(self, event_type: str, details: str = ""):
        """
        Logs a single event to the CSV file.
        """
        if not self.recording_active or not self._csv_writer:
            return
        
        try:
            timestamp = datetime.now().isoformat()
            self._csv_writer.writerow([timestamp, event_type, details])
            # Flushing the file buffer after each write guarantees that performance
            # data is written to disk immediately, preventing data loss.
            self._performance_file.flush()
        except (IOError, csv.Error) as e:
            print(f"[LoggingHandler] Error writing to performance file: {e}")

    def _save_transcript(self):
        """
        Internal method to save the current transcript data to its JSON file.
        """
        if not self.transcript_path:
            return
            
        try:
            with open(self.transcript_path, 'w', encoding='utf-8') as f:
                json.dump(self._transcript_data, f, indent=4, ensure_ascii=False)
        except IOError as e:
            print(f"[LoggingHandler] Error: Could not save transcript file: {e}")
