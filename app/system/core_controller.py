# will split main_window processing code into here.

from app.ui.main_window import MainWindow
from app.ui.application_window import ApplicationsOverlay


from app.ai.llm import BeepBoopLLM
from app.ai.prompts import Prompt

from app.io.audio.audio_control import AudioController
from app.io.audio.audio_output import AudioOutputThread

from app.system.settings import HOME_TESTING, INTRO_TEXT, DEVELOPER_MODE, RECORDING_ACTIVE
from app.system.sm import Expression
from app.system.logging_handler import LoggingHandler
from app.ai.actions import IntentPipeline
from app.games.Sing.jinglebell import JingleBellSinger

from PyQt6.QtCore import QTimer

import atexit
import logging
import os
import time # For performance metric (latency) calculations

# TODO: deliberate on whether to use old conversation_history
#       system, or whether to go full on in rabia's system

if not HOME_TESTING:
    from app.io.motion.motor import MotorController
    from app.io.motion.servo import ServoController
    from app.io.motion.sensor import MotionDetectorThread
    from app.io.image.camera import PresenceDetector
    from app.io.audio.sound_direction import SoundDirectionThread
    from app.io.motion.movement import Movement

    from app.games.tongue.tongue import TongueGame
    from app.games.bubblepop.bubble_pop import BubblePopGame
    from app.games.tictactoehand.tic_tac_toe_hand import TicTacToeHandGame

class Controller():
    if not HOME_TESTING:
        def __init__(self, window: MainWindow, audio: AudioController,
                    llm: BeepBoopLLM, motor: MotorController,
                    servo: ServoController,
                    presence: PresenceDetector,
                    motion_thread: MotionDetectorThread,
                    sound_direction_thread: SoundDirectionThread,
                    logging_handler: LoggingHandler
                    ):
            self.window = window
            self.audio = audio
            self.llm = llm
            self.motor = motor
            self.servo = servo
            self.presence = presence
            self.motion_thread = motion_thread
            self.sound_direction_thread = sound_direction_thread

            self.logging_handler = logging_handler

            self.movement = Movement(self.motor, self.servo)
            self.window.movement = self.movement

            self.presence.on_presence_change = self.handle_presence_change
            self.presence.on_wave_detected = self.handle_wave_gesture
            self.presence.newFrame.connect(self.window.update_camera_preview)

            self.motion_thread.motionDetected.connect(self.handle_motion_detected)
            
            self._motor_stop_timer = QTimer(self.window)
            self._motor_stop_timer.setSingleShot(True)
            self._motor_stop_timer.timeout.connect(self.motor.stop)

            self.window.motor_controller = motor
            self.window.servo_controller =  servo

            self.sound_direction_thread.angleChanged.connect(self.on_sound_direction_update)
            self.sound_direction_thread.error.connect(self.on_sound_direction_error)
            self.sound_direction_thread.start()


            self.shared_init()


    else:
        def __init__(self, window: MainWindow, audio: AudioController,
                    llm: BeepBoopLLM,
                    logging_handler: LoggingHandler
                    ):
            self.window = window
            self.audio = audio
            self.llm = llm
            self.motor = None
            self.servo = None
            self.presence = None
            self.motion_thread = None
            self.sound_direction_thread = None
            self.logging_handler = logging_handler
                
            self.shared_init()



    def shared_init(self):
        self.logger = logging.getLogger("CoreController")

        self.active_application_name = None
        self.active_application_thread = None
        self.conversation_history = []
        self.jingling = False
        self._jingle_thread = None
        #self.audio_output_thread = AudioOutputThread()
        #self.audio_output_thread.start()

        atexit.register(self.audio.stop_all)

        self.window.onMicStart = self.onMicStart
        self.window.onMicConfirm = self.onMicConfirm

        # --- Signal Connections ---
        # Connections for core UI, sidebar, and developer/investigator controls.
        self.window.sidebar.showConversationHistory.connect(self.show_memory)
        self.window.sidebar.startRecording.connect(self.start_recording_session)
        self.window.sidebar.stopRecording.connect(self.stop_recording_session)

        self.window.immersive_cancel_button.clicked.connect(self.onMicCancel)
        self.window.chat.micStart.connect(self.onMicStart)
        self.window.chat.micConfirm.connect(self.onMicConfirm)
        self.window.chat.micCancel.connect(self.onMicCancel)
        self.window.chat.wakePressed.connect(self.wake_with_button)
        self.window.clear_memory_button.clicked.connect(self.clear_memory)
        self.window.face.faceReady.connect(self.on_face_ready)
        self.window.chat.sendTyped.connect(self.onUserTyped)
        self.window.immersive_mic_button.clicked.connect(self.onMicStart)
        self.window.game_close_button.clicked.connect(self.stop_application)
        self.window.sidebar.showApplicationWindow.connect(self.show_applications_window)
        # --- User-mode bottom bar connections (step 5) ---
        self.window.user_wake_button.clicked.connect(self.wake_with_button)
        self.window.user_send_button.clicked.connect(self._handle_user_text_submit)
        self.window.user_input_line.returnPressed.connect(self._handle_user_text_submit)

        self.window.immersive_sing_button.clicked.connect(self.on_sing_button_clicked)
        self.window.user_sing_button.clicked.connect(self.on_sing_button_clicked)



        self.audio.wakeHeard.connect(self.wake_from_sleep_phrase)
        self.audio.sttReady.connect(self._handleSTTAudio)
        self.audio.sttFailed.connect(self._handleSTTCancel)
        self.window._idleTimer.timeout.connect(self.enter_sleep)

        self.audio.speechDetected.connect(self.on_passive_speech_detected)
        self.actions = IntentPipeline(self)

        if RECORDING_ACTIVE:
            self.logger.info("Auto-starting recording session based on settings.")
            self.logging_handler.start_recording()
        
        if not DEVELOPER_MODE:
            self.logger.info("Auto-switching to User Mode (Developer Mode is OFF)")
            self.window.toggle_immersive_mode()

        # Applications overlay: when a tile is clicked, launch that app.
        if hasattr(self.window, "apps_panel"):
            self.window.apps_panel.applicationSelected.connect(self.launch_application)


    def _handle_user_text_submit(self):
        """
        Handles text submitted from the User-mode bottom input bar.
        """
        text = self.window.user_input_line.text().strip()
        if not text:
            return

        # Clear the text box in user mode
        self.window.user_input_line.clear()

        # Reuse the same handler used by developer-mode ChatArea
        self.onUserTyped(text)


    def on_sing_button_clicked(self):
        """
        Toggle BeepBoop singing.

        - When not singing: start Jingle Bells, switch expression to TALKING.
        - When already singing: stop and go back to IDLE.
        """
        if not self.jingling:
            print("NOT_JINGLING")
            self._start_singing_jingle_bells()
        else:
            print("JINGLING")
            self._stop_singing_jingle_bells(user_requested=True)

    def _start_singing_jingle_bells(self):
        """
        Start the Jingle Bells singing and switch UI to 'singing' state.
        """
        if self.jingling:
            return

        self.logger.info("Starting Jingle Bells singing.")
        self.jingling = True
        self.window._is_singing = True

        self.window._pre_sing_expression = self.window.get_current_expression()
        
        self.window.set_robot_expression(Expression.TALKING)

        # Start (or restart) the JingleBellSinger thread
        #  TODO MAKE SURE JINGLING STOPS WHEN ANYTHING ELSE HAPPENS!
        if self._jingle_thread is not None:
            try:
                self._jingle_thread.finished.disconnect(self._on_jingle_finished)
            except Exception:
                pass

        self._jingle_thread = JingleBellSinger(self.window)
        self._jingle_thread.finished.connect(self._on_jingle_finished)
        self._jingle_thread.start()
        # -----------------------------------------------------

        self.window._update_sing_button_appearance()

    def _stop_singing_jingle_bells(self, user_requested: bool = False):
        """
        Stop Jingle Bells if it is active, and restore UI state.

        user_requested = True  → stop because user pressed the red ✕,
                                 expression goes back to IDLE.
        user_requested = False → stop because something else interrupted
                                 (history, STT, game, etc.), expression
                                 returns to previous value if known.
        """

        if not self.jingling:
            return

        self.logger.info(f"Stopping Jingle Bells (user_requested={user_requested}).")

        # Try to stop the singer thread if it is still running
        if self._jingle_thread is not None:
            """try:
                # Prefer a graceful stop if the thread supports it
                if hasattr(self._jingle_thread, "requestInterruption"):
                    print("REQUESTING INTERRUPTION")
                    self._jingle_thread.requestInterruption()
                    
                elif hasattr(self._jingle_thread, "stop"):
                    self._jingle_thread.stop()
                    print("STOPPING")
                # As a last resort, terminate if still running
                elif self._jingle_thread.isRunning():
                    print("TERMINATING")
                    self._jingle_thread.terminate()
            except Exception as e:
                self.logger.error(f"Error stopping JingleBellSinger: {e}")"""
            self._jingle_thread.stop = True

            self._jingle_thread = None
        # --------------------------------------------------------

        self.jingling = False
        self.window._is_singing = False

        # Decide which expression to show after stopping
        if user_requested:
            target_expr = Expression.IDLE
        else:
            target_expr = self.window._pre_sing_expression or Expression.IDLE

        self.window.set_robot_expression(target_expr)
        self.window._update_sing_button_appearance()

    def _on_jingle_finished(self):
        """
        Slot called when JingleBellSinger finishes naturally.
        Treat this the same as a non-user stop so we restore the
        pre-singing expression if possible.
        """
        self._stop_singing_jingle_bells(user_requested=False)


    def launch_application(self, application_name: str):
        """
        Launches a selected application.
        """
        self.logger.debug(f"launch_application: name: {application_name}")

        self._stop_singing_jingle_bells()

        if self.active_application_name == application_name:
            self.logger.warning(f"'{application_name}' is already the active mode. No action taken.")

            self.window.toggleSidebar(force_close=True)
            return

        self.window.toggleSidebar(force_close=True)
        self.logger.debug("Not getting stuck after toggleSidebar.")

        if self.active_application_thread and self.active_application_thread.isRunning():
            self.logger.info("Application already running.")
            self.stop_application()

        self.logger.debug(f"HOME_TESTING: {HOME_TESTING}, {type(HOME_TESTING)}")
        if not HOME_TESTING:
            self.logger.debug("Got to this point.")
            # Common UI setup for games
            if application_name in ("tongue_game", "bubble_pop", "tictactoe_hand"):
                self.logger.debug("APP IN LIST")
                self._game_mode_active = True

                # Stop main camera & hide everything except game view
                self.stop_main_camera()
                
                self.window.launch_application_UI()
            
            # --- Tongue Game (existing) ---
            if application_name == "tongue_game":
                self.logger.info("Launching tongue_game")
                self.window.application_meme_view.show()

                self.active_application_thread = TongueGame(self.window)
                self.active_application_thread.cameraFrameReady.connect(self.window.update_application_camera_view)
                self.active_application_thread.memeFrameReady.connect(self.window.update_application_meme_view)
                self.active_application_thread.gameFinished.connect(self.stop_application)
                self.active_application_thread.errorMessage.connect(self.show_application_error)
                self.active_application_thread.start()

                self.active_application_name = "tongue_game"

            # --- Bubble Pop Game (new) ---
            elif application_name == "bubble_pop":
                # Only use the left view; hide meme view
                self.logger.info("Launching bubble_pop")
                self.window.application_meme_view.hide()

                self.active_application_thread = BubblePopGame(self.window)
                self.active_application_thread.frameReady.connect(self.window.update_application_camera_view)
                self.active_application_thread.gameFinished.connect(self.stop_application)
                self.active_application_thread.errorMessage.connect(self.show_application_error)
                self.active_application_thread.start()

                self.active_application_name = "bubble_pop"

            # --- Tic Tac Toe Hand Game (new) ---
            elif application_name == "tictactoe_hand":
                self.logger.info("launching tictactoe_hand")
                self.window.application_meme_view.hide()

                self.active_application_thread = TicTacToeHandGame(self.window)
                self.active_application_thread.frameReady.connect(self.window.update_application_camera_view)
                self.active_application_thread.gameFinished.connect(self.stop_application)
                self.active_application_thread.errorMessage.connect(self.show_application_error)
                self.active_application_thread.start()

                self.active_application_name = "tictactoe_hand"

            # --- Main Chat (default mode) ---
            elif application_name == "main_chat":
                self.stop_application()
            
            if self.active_application_name:
                self.logging_handler.log_event(f"game_start_{self.active_application_name}")
        
    def stop_application(self):
        """
        Quits a selected application and resets to the bot's base form.
        """
        self.logger.debug("stop_application")

        if self.active_application_name:
            self.logging_handler.log_event(f"game_stop_{self.active_application_name}")

        if self.active_application_thread:
            if self.active_application_thread.isRunning():
                self.active_application_thread.stop()
            self.active_application_thread = None

        self.active_application_name = None
        self._game_mode_active = False

        self.window.stop_application_UI()


        if not HOME_TESTING:
            self.logger.info("[MainWindow] Re-initializing presence detector for main UI.")

            if self.presence and self.presence.running:
                self.presence.stop()

            self.presence = PresenceDetector(
                camera_index=0,
                show_preview=False
            )

            self.presence.on_presence_change = self.handle_presence_change
            self.presence.on_wave_detected = self.handle_wave_gesture
            self.presence.newFrame.connect(self.window.update_camera_preview)
            self.presence.start()

        self.window._layout_overlays()

    def show_application_error(self, message: str):
        """
        Stops an application and logs the error.
        """

        self.logger.error(f"APPLICATION ERROR: {message}")

        self.stop_application()

    def show_applications_window(self):
        """
        Brings up the in-window application selection overlay (no separate dialog).
        """
        self.logger.debug("show_applications_window")

        if self.active_application_thread and self.active_application_thread.isRunning():
            self.logger.warning(
                "An application is currently running. The selection menu will now open."
            )

        self.window.show_applications_overlay()

    if not HOME_TESTING:
        #@QtCore.pyqtSlot()
        def handle_motion_detected(self):
            if self.window.get_current_expression() == Expression.SLEEP:
                print("[EVENT] Motion detected via HC-SR04. Waking robot from sleep.")
                self.sleep_to_idle()

        def start_main_camera(self):
            if not self.presence.running:
                print("[MainWindow] Restarting presence detector.")
                self.presence.start()

        def stop_main_camera(self):
            if self.presence.running:
                print("[MainWindow] Stopping presence detector to free camera.")
                self.presence.stop()
    
        def handle_presence_change(self, is_present: bool):
            print(f"[CALLBACK] Presence changed: {is_present}")
            if is_present:
                print("[EVENT] Person detected. Robot is now aware and waiting for a wave to wake up.")
            else:
                print("[EVENT] Person left, resetting idle timer.")
                self.window.reset_idle_timer()

        def handle_wave_gesture(self):
            print(f"[CALLBACK] Wave gesture detected.")
            status = self.presence.get_presence_status()
            is_present = status['is_present']

            if self.window.get_current_expression() == Expression.SLEEP and is_present:
                self.logger.info("[EVENT] Wave detected while person is present. "
                                 "Waking robot from sleep.")
                self.sleep_to_idle()
            else:
                self.logger.info("[EVENT] Wave detected, but robot is already "
                                 "awake or no person is present. Ignoring.")

    def set_robot_state(self, expr: Expression):
        """
        Central method to update both the UI and the Physical Robot.
        """
        print(f"Setting robot expression to {expr}")
        self.window.set_robot_expression(expr)
        if not HOME_TESTING:
            self.movement.handle_expression(expr)
    
    def onUserTyped(self, text: str):
        """
        Update handler for the user sending a text message directly to the LLM.
        """

        self.logger.debug("Event onUserTyped")

        self._interrupt_speech()

        self.audio.stop_wake_word_listening()
        if self.window.get_current_expression() == Expression.SLEEP:
            self.sleep_to_idle()
        self._ask_llm_with_thinking(text)

    def on_face_ready(self):
        """
        Executes once the face is set up and ready to display.
        """

        self.logger.debug("Event on_face_ready")

        self.audio.start_background_listener()

        if not HOME_TESTING:
            self.presence.start()
            self.motion_thread.start()

        self.enter_sleep()

    def enter_sleep(self):
        """
        Returns the bot to the sleeping state.
        """

        self.logger.debug("Event enter_sleep")

        self.audio.stop_stt_listening()
        self.audio.start_wake_word_listening()
        self.window.show_sleep()

    def wake_with_button(self):
        """
        Executes when the "wake up beepboop" button is pressed.
        """

        self.logger.debug("Event wake_with_button")

        self._interrupt_speech()
        self.sleep_to_idle()

    def wake_from_sleep_phrase(self):
        """
        Executes when the wake word is heard while asleep.
        """

        self.logger.debug("Event wake_from_sleep_phrase")

        self.sleep_to_idle()

    def sleep_to_idle(self):
        """
        Handles the state change from sleeping to being idle.
        """

        self.logger.debug("Event sleep_to_idle")

        self.audio.stop_wake_word_listening()
        self.window.sleep_to_idle()

        # NEW: log greeting to chat history + UI
        self.conversation_history.append({"sender": "robot", "text": INTRO_TEXT})
        self.window.append_chat_message("bot", INTRO_TEXT)

        self.speak(
            INTRO_TEXT,
            expr=Expression.TALKING,
            on_done=lambda: self.set_robot_state(Expression.IDLE),
        )  




    def start_stt_mode(self):
        """
        Updates the bot to begin listening to user voice input.
        """

        self.logger.debug("Event start_stt_mode")

        self.window.begin_STT_display()
        self.audio.start_stt_listening()
    
    def start_stt_mode_delayed(self, time: int = 0):
        """
        Same as start_stt_mode, with a variable delay enabling smoother
        animations.
        """

        self.logger.debug(f"Event start_stt_mode_delayed, time {time}")

        self.window.update_with_delay(
            time,
            lambda: self.window.begin_STT_display()
        )
        self.audio.start_stt_listening()

    def onMicStart(self):
        """
        Executes when the user presses the mic button.
        """

        self.logger.debug("Event onMicStart")

        self._interrupt_speech()

        if self.window.get_current_expression() == Expression.SLEEP:
            self.sleep_to_idle()
            self.start_stt_mode_delayed(250)
        else:
            self.start_stt_mode()

    def onMicConfirm(self):
        """
        Executes once the mic confirm button is pressed.
        """

        self.logger.debug("Event onMicConfirm")

        self.audio.process_stt_buffer()

    def onMicCancel(self):
        """
        Executes once the mic cancel button is pressed.
        """

        self.logger.debug("Event onMicCancel")

        self.audio.stop_stt_listening()
        self._handleSTTCancel("cancelled")

    def _handleSTTAudio(self, audio_data):
        """
        Executes once audio data has been gathered from the STT process,
        transforming the bot into its thinking state.
        """

        self.logger.debug("Event _handleSTTAudio")

        self.window._reset_immersive_mode_ui()

        try:
            text = self.audio.recognizer.recognize_google(audio_data)
            self.window.set_chat_text(text)
            self.set_robot_state(Expression.THINKING)
            self._ask_llm_with_thinking(text)

        except Exception as e:
            self._handleSTTCancel(f"Could not recognize speech: {e}")

    def _handleSTTCancel(self, reason: str):
        """
        Handles the case where STT has been discarded or failed.
        """
        self.logger.debug(f"Event _handleSTTCancel, reason {reason}")

        self.window._reset_immersive_mode_ui()

        if "Could not recognize speech" in reason:
            self.speak(
                "I am sorry, I could not understand what you said.",
                expr=Expression.TALKING,
                on_done=lambda: self.set_robot_state(Expression.IDLE)
            )
        
        # manual cancel
        else:
            self.set_robot_state(Expression.IDLE)
            # self.audio.start_passive_listening()
        

    def _ask_llm_with_thinking(self, user_text: str):
        """
        Orchestrates the process of asking the LLM a question.
        This function handles UI updates and data logging for the user's turn.
        """
        self.logger.debug(f"Event _ask_llm_with_thinking, text: {user_text}")

        # 1) Log the user's interaction to the UI and conversation history.
        self.conversation_history.append({"sender": "user", "text": user_text})
        self.window.append_chat_message("user", user_text)
        # Log to the study file if a recording session is active.
        self.logging_handler.log_interaction("user", user_text)

        self.set_robot_state(Expression.THINKING)
        self.window.reset_idle_timer()

        self._ask_llm(user_text)


    def _ask_llm(self, user_text: str):
        """
        Sends a text query to the LLM and starts the latency timer.
        """
        self.logger.debug(f"Event _ask_llm, text: {user_text}")


        self.llm.memory.add_turn("user", user_text)

        # Performance Measurement: Capture the start time just before invoking
        # the LLM. This timestamp is passed through the Prompt thread to be
        # used for calculating the total response latency.
        start_time = time.time()
        self.prompt = Prompt(self.llm, user_text, start_time)
        self.prompt.finishedResult.connect(self.handle_model_result)
        self.prompt.failed.connect(self.llm_fail)
        self.prompt.start()


    def llm_fail(self, reason: str):
        """
        Handles LLM failure by updating the UI and logging the error.
        """
        self.logger.warning(f"Event llm_fail, reason: {reason}")

        self.conversation_history.append({"sender": "system", "text": reason})
        self.window.showFailedLLM(reason)
        self.audio.start_wake_word_listening()

    def handle_model_result(self, reply: str, emotion: str, action: str, start_time: float):
        """
        Handles a successful LLM response.

        This function logs the robot's response, calculates and logs the
        response latency, and initiates the speech synthesis process.
        """
        # Performance Measurement: Calculate the total time from prompt submission
        # to result reception and log it as a performance metric.
        duration_ms = (time.time() - start_time) * 1000
        self.logging_handler.log_event("llm_latency", f"{duration_ms:.2f}")

        self.logger.debug(
            f"Emotion: {emotion} | Action: {action} | Latency: {duration_ms:.2f}ms"
            f"latency: {duration_ms:.2f}ms"
        )

        # --- SAD PATH: only show the two sad lines, no normal reply in chat ---
        if emotion == "Sad":
            sad_first = "Why you say this to BeepBoop, BeepBoop is sad."
            sad_second = "BeepBoop is sad and need to sleep for a while."

            # Log and display only the sad lines
            self.conversation_history.append({"sender": "robot", "text": sad_first})
            self.logging_handler.log_interaction("robot", sad_first)
            self.window.append_chat_message("bot", sad_first)

            def after_error():
                self.conversation_history.append(
                    {"sender": "robot", "text": sad_second}
                )
                self.logging_handler.log_interaction("robot", sad_second)
                self.window.append_chat_message("bot", sad_second)
                self.speak(
                    sad_second,
                    expr=Expression.SLEEP,
                    on_done=self.enter_sleep,
                )

            self.speak(
                sad_first,
                expr=Expression.ERROR,
                on_done=after_error,
            )

        # --- HAPPY / ACTION PATH ---
        else:
            self.conversation_history.append({"sender": "robot", "text": reply})
            self.logging_handler.log_interaction("robot", reply)
            self.window.append_chat_message("bot", reply)

            def on_speaking_done():
                self.set_robot_state(Expression.IDLE)
                self.audio.start_wake_word_listening()
                
                # --- EXECUTE LLM ACTION ---
                if action and action.lower() != "none":
                    self.logger.info(f"LLM requested action: {action}")
                    
                    # Look up the action in the IntentPipeline/SkillsManager
                    found_skill = False
                    if hasattr(self, 'actions') and hasattr(self.actions, 'skills'):
                        for skill in self.actions.skills:
                            if skill["name"].lower() == action.lower():
                                self.logger.info(f"Executing skill: {skill['name']}")
                                # Execute skill (pass empty text as it's triggered by LLM)
                                skill["action"]("") 
                                found_skill = True
                                break
                    
                    if not found_skill:
                        self.logger.warning(f"LLM requested unknown action: {action}")

            self.speak(
                reply,
                expr=Expression.TALKING,
                on_done=on_speaking_done,
            )

    # TODO: fix all this shite
    def speak(self, text: str, expr: Expression, on_done=None):
        """
        Begins the text-to-speech chain.
        """
        self.logger.debug(f"Event speak, text: {text}, expression: {expr}")

        self.audio.stop_wake_word_listening()
        self.post_speak_next = on_done

        # Connect signals (ensure no duplicates)
        try: self.audio.ttsReady.disconnect() 
        except TypeError: pass
        
        self.audio.ttsReady.connect(
            lambda: self.handle_synthesis_finished(expr, text)
        )

        try: self.audio.ttsFinished.disconnect()
        except TypeError: pass
        self.audio.ttsFinished.connect(self.post_speak)

        # --- Gemini 3 flash compatibility fix: Clean text for audio ---
        # Remove asterisks (*) used for markdown emphasis so TTS speaks naturally.
        # We keep the original 'text' for the UI display in handle_synthesis_finished.
        audio_text = text.replace("*", "")
        self.logger.debug(f"Sending cleaned text to TTS: {audio_text}") 
        # ---------------------------------------

        self.audio.speak_text(text)

    def handle_synthesis_finished(self, expr: Expression, text: str):
        """
        Triggered by ttsReady. Audio is loaded and starting NOW.
        """
        self.logger.debug(f"Audio ready. Switching state to {expr}")
        self.set_robot_state(expr)
        self.window.showRobotText(expr, text)

        
    def post_speak(self):
        """
        Executes once the model has finished speaking its response.
        """
        self.logger.debug("Event post_speak")

        cb = getattr(self, "post_speak_next", None)
        self.post_speak_next = None
        if cb:
            try:
                cb()
            except Exception:
                self.set_robot_state(Expression.IDLE)
        elif self.window.face.currentExpression not in (
            Expression.SLEEP,
            Expression.ERROR,
            Expression.RECOVERY,
        ):
            self.set_robot_state(Expression.IDLE)

        # disabling passive listening
        """
        if not HOME_TESTING:
            QTimer.singleShot(200, self.audio.start_passive_listening)
        else:
            self.audio.start_passive_listening()
        """

        self.window.reset_idle_timer()

    def _interrupt_speech(self):
        """
        Interrupts any currently playing speech.
        """
        self.logger.info("Interrupting Speech")
        self.audio.stop_outputs()

    def on_sound_direction_update(self, update: int):
        """
        Triggers upon the sound direction thread sending
        an update.
        """
        self.window.update_sound_direction(str(update))

    def on_sound_direction_error(self, message: str):
        """
        Triggers upon the sound direction thread sending
        an error.
        """
        self.logger.error(f"[Sound Direction Error] {message}")
        self.window.update_sound_direction("ERROR")

    def show_memory(self):
        """
        Triggers when the user wants to show the conversation history.
        Uses the controller's conversation_history so that greetings,
        sad phrases, errors, etc. are all included.
        """
        self.logger.info("Showing chat history")
        self.window.show_history_dialog(self.conversation_history)

        for item in self.conversation_history:
            sender = item.get("sender")
            text = item.get("text")
            self.logger.debug(f"{sender}: {text}")

    def clear_memory(self):
        """Clears the conversation memory stored by BeepBoop."""
        self.llm.clear_memory()
        self.conversation_history = []
        # Couldn't see where this was mean't to be used.
        # self.window.update_memory_cleared()
        self.logger.info("Conversation memory cleared.")


    # --- Data Recording Session Controls ---
    def start_recording_session(self):
        """
        Starts a new data recording session, invoked by the investigator UI.
        """
        if not RECORDING_ACTIVE:
            self.logger.info("Recording is disabled via settings (RECORDING_ACTIVE=False).")
            return

        self.logger.info("--- STARTING RECORDING SESSION ---")
        self.logging_handler.start_recording()

    def stop_recording_session(self):
        """
        Stops the current data recording session, invoked by the investigator UI.
        """
        self.logger.info("--- STOPPING RECORDING SESSION ---")
        self.logging_handler.stop_recording()
    # --- End of Data Recording Session Controls ---

    def on_passive_speech_detected(self):
        """
        Triggered when user speaks during the conversational window.
        Updates UI to show listening state without needing a button press.
        """
        self.logger.info("Passive speech detected. Starting STT UI.")
        self.window.reset_idle_timer() 
        self.start_stt_mode()

    # TODO: Work this into mainwindow's closevent.
    # Currently unused.
    def closeEvent(self, event):
        """
        Close the model cleanly.
        """
        self.logger.debug("Event closeEvent")

        self.audio.stop_all()

        if self.sound_direction_thread is not None:
            try:
                self.sound_direction_thread.stop()
                self.sound_direction_thread.wait(1000)
            except Exception as e:
                print(f"[SoundDirection] Error stopping thread: {e}")


        if not HOME_TESTING:
            self.motor.stop()
            self.presence.stop()
            self.motion_thread.stop()
            self.stop_arm_wave()

        self.stop_application()
