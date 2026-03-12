# State Machine

---

## Overview

The robot is a social assistant that accepts three input streams:

* **Text / Speech input** (user typing or speaking) — processed into text which is sent to an LLM.
* **Camera input** — used to detect and track a person so the robot faces the user while interacting.
* **Ultrasonic sensor(s)** — used for collision/safety detection and as a wake gesture (hand wave).

This state machine is currently a standalone program - not integrated with any other part of the project. To run the program:

```
cd state-machine
python sm.py
```

**Posting events**

Post events to the FSM via the event queue. Example:

```python
post_later(0.5, Event.SEN_WAKE)
post_later(1.0, Event.CAM_PERSON_DETECTED)
post_later(2.0, Event.SPEECH_INPUT_START)
post_later(4.0, Event.SPEECH_INPUT_END, {"text": "Hello BeepBoop, what's the time?"})
```

This can be found in the demo_sequence method.

---

## States

![State Machine](state-machine.png)

* **SLEEP**

  * Default passive state.

* **IDLE**

  * Enters when a person or object detected nearby. Will scan for a user if nearby and move/orient towards them.

* **LISTENING**

  * Actively capturing user input (text or speech). Will orient towards the user during this state as well.

* **THINKING**

  * The robot sends the processed prompt to an LLM (remote or local) and waits for a response. Visual feedback (LEDs, animation) may indicate processing.

* **SPEAKING**

  * Plays TTS audio of the LLM response. SPEAKING is interruptible by `USER_INTERRUPT` or safety events.

* **ERROR**

  * Entered on safety events (collision), hardware or software faults, or repeated failures. Stops motion and audio and awaits human intervention or automated recovery.

* **RECOVER**

  * Attempts to restore subsystems and returns to IDLE on success.

---

## Events (inputs)

* `SEN_WAKE` — ultrasonic sonic sensor detects something nearby.
* `CAM_PERSON_DETECTED` — camera detects a person.
* `CAM_PERSON_LOST` — camera loses the person beyond a timeout.
* `TEXT_INPUT` — typed text input (payload: `{ "text": "..." }`).
* `SPEECH_INPUT_START` / `SPEECH_INPUT_END` — marks start/end of an utterance (SPEECH_INPUT_END payload can include ASR text).
* `CHAT_RESPONSE` — LLM returned a response (payload: `{ "response": "..." }`).
* `CHAT_TIMEOUT` — LLM did not respond in the allotted time.
* `SEN_OBSTACLE` — ultrasonic reports an obstacle too close (safety event). Handled externally from the main FSM.
* `USER_INTERRUPT` — user interrupts the robot while speaking (wave, new input, or explicit interrupt signal).
* `AWAKE_TIMEOUT`, `LISTEN_TIMEOUT` — internal timeout events.
* `SPEECH_OUTPUT_DONE` — TTS playback finished.
* `ERROR_RESOLVED`, `RECOVERY_OK` — recovery events.
* `EMERGENCY_STOP` — highest-priority emergency stop.

---

## Default timing parameters (tunable)

These defaults are reasonable starting points; tune them for your robot and environment.

* `IDLE_TIMEOUT` = 5 s — how long AWAKENED waits for a user prompt before returning to IDLE.
* `LISTEN_TIMEOUT` = 8 s — max silence waiting for the user to finish speaking.
* `CHAT_MAX_WAIT` = 6 s — LLM call timeout.
* `SPEAK_MAX_TIME` = 10 s — safety cap on audio playback.

---

## Implementation notes

The provided Python implementation uses:

* `Enum` for `State` and `Event` definitions.
* A `Message` dataclass (`event` + optional `payload`) for events posted on a queue.
* A thread-safe `queue.Queue` for event delivery and a background thread that runs the FSM event loop.
* `match`/`case` (Python 3.10+) to implement the switch-like state handling.
* `threading.Timer` for timeouts and to simulate asynchronous LLM/TTS delays in the demo.

**Key files / objects** (example names):

* `sm.py` — contains `RobotFSM` class, `State`, `Event`, and example demo sequence.
* `Message` dataclass — `Message(event: Event, payload: Optional[Dict[str, Any]] = None)`.

