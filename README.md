## Raspberry Pi Setup Instructions

This project requires a specific setup sequence on a Raspberry Pi running Raspberry Pi OS (Bookworm) to handle system-level dependencies. (NEW DATA LOGGING INFO AT THE BOTTOM)

**1. Install System Dependencies:**

First, install the required Qt6 libraries using the `apt` package manager. These are necessary for the user interface and are not handled by `pip`.

```bash
sudo apt-get update
sudo apt-get install -y python3-pyqt6 python3-pyqt6.qtwebengine
```

**2. Create a Virtual Environment:**

Create a Python virtual environment that has access to the system packages we just installed. This is critical for preventing library conflicts.

```bash
python3 -m venv .venv --system-site-packages
```

**3. Activate the Environment:**

Activate your new virtual environment.

```bash
source .venv/bin/activate
```

**4. Install Python Packages:**

Finally, install all the required Python packages using the `requirements.txt` file. 

```bash
pip install -e .
```

**5. Create .env file**  

In the root directory, create a file named ".env", and enter the following lines:  
GOOGLE_API_KEY="{API KEY HERE}"  
USER_AGENT="BeepBoop Bot"  
GRPC_VERBOSITY="NONE"  
HOME_TESTING="True/False" (dependent on if on Pi (False) or normal PC (True))  

**6. Run the Application:**

The entry point for this project is `main.py`. From root directory:

```bash
cd app
python main.py
```

# Git Workflow

This section describes the recommended Git workflow for contributing to the project.

**1. Create a Branch from Gitlab**

Go to Code --> Branches --> New Branch --> Create Branch

Fetch the latest branches in local terminal:

   ```bash
   git fetch origin
   ```


**2. Create a new local branch based on a remote branch**
   ```bash
git checkout -b my_branch origin/my_branch
   ```

**3. Do Your Work Locally**

After making changes, stage the files

   ```bash
git add <files>
   ```

Commit your work:
   ```bash
git commit -m "Describe your change here"
   ```


**4. If Your Work Is Already Based on the Latest Main**

Simply push your changes:
```bash
git push
```

**5. Create a Merge Request (MR)**

1. Open GitLab and create a new Merge Request.
2. Wait for approval.
3. When approved, merge into `main`.

**6. Rebase (If NEEDED)**

Fetch the latest main branch:

   ```bash
   git fetch origin
   ```

Rebase onto the latest main:
   ```bash
git rebase origin/main
   ```

If conflicts appear, resolve them, then stage the resolved files:

   ```bash
   git add <conflicted-files>
   ```

Continue the rebase:
   ```bash
git rebase --continue
```

After a successful rebase, push your branch:

   ```bash
   git push --force
   ```


BOOM!


## Data Logging (Stored in app/logs, not /logs)

This project includes a robust data logging system designed to collect objective metrics and interaction data for research and performance analysis. This system is crucial for evaluating the robot's behavior, user interactions, and the efficiency of its internal processes.

### What Data Is Logged?
The logging system captures the following types of data during a "recording session":
- **Conversation Transcripts:** Full records of user inputs and robot responses, including the sender (user/robot) and the text content.
- **Performance Metrics:** Key performance indicators such as LLM response latency (the time taken for the language model to generate a reply).
- **System Events:** Important events and states within the application, such as changes in the robot's expression, audio processing states, and application launches/stops.

### How Data Logging Works
Data logging is managed through "recording sessions." When a recording session is active, all relevant interactions and metrics are written to a dedicated log file. This allows for clear segmentation and analysis of data collected during specific experimental runs or usage periods.

### Log File Location and Structure
All recording session logs are stored in the `logs/` directory within the project's "app" folder. Each recording session creates a new subdirectory named `session_YYYY-MM-DD_HH-MM-SS`, containing the following files:
- `interactions.log`: Contains chronological records of all user and robot utterances, along with timestamps.
- `performance.log`: Stores performance-related metrics, such as LLM latency, with timestamps.
- `system_events.log`: Records significant system events and state changes.

### Controlling Data Recording
Data recording sessions can be initiated and stopped via the **Investigator Controls** in the application's sidebar.
- **Start/Stop Recording Button:** In Developer Mode, the sidebar includes a toggle button labeled "Start Recording" or "Stop Recording."
    - Click "Start Recording" to begin a new session. The button text will change to "Stop Recording."
    - Click "Stop Recording" to end the current session. The button text will revert to "Start Recording."

This allows investigators to precisely control when data collection begins and ends, ensuring data integrity for research purposes.
