<div align="center">

# BeepBoop at the TechHub: A Case Study of a Low-Cost LLM-Driven Social Robot for University Helpdesk Support


<br>

<a href="docs/ICSR2026_BeepBoop.pdf" style="text-decoration:none;">
  <img alt="paper" src="https://img.shields.io/badge/📄%20Paper-Read%20the%20Paper-2f2f2f?style=for-the-badge&logoColor=white" />
</a>
<a href="app/" style="text-decoration:none;">
  <img alt="code" src="https://img.shields.io/badge/Code-Available-2f2f2f?style=for-the-badge&logo=github&logoColor=white" />
</a>
<a href="#demo-video" style="text-decoration:none;">
  <img alt="demo" src="https://img.shields.io/badge/🎥%20Demo-View%20Video-2f2f2f?style=for-the-badge&logoColor=white" />
</a>
</div>

---

## Abstract

Frontline university helpdesks often face recurrent surges of routine enquiries, leading to delays and reduced service quality.  

**BeepBoop** explores a low-cost embodied helpdesk support approach for natural language question answering by combining retrieval grounding for domain relevance, lightweight dialogue memory for short multi-turn exchanges, explicit transparency cues to make delay and system state legible to users, and fallback behaviours for uncertainty and failure cases.

The system was deployed as a social robot in the **iSolutions Tech Hub at the University of Southampton**, where it was designed to answer IT-related and general university questions through multimodal interaction. Across deployment and controlled user trials, participants described the interaction as approachable and useful, with transparent feedback cues helping to manage expectations despite non-trivial end-to-end response latency.

---

## Introduction

University helpdesks regularly handle a large number of repetitive first-line enquiries, especially during peak periods such as the beginning of term and assessment seasons. While modern LLM-based assistants can improve access to institutional information, many remain screen-based and reactive, offering limited social engagement compared to face-to-face support.

BeepBoop was developed as a **low-cost, LLM-driven social robot** for university helpdesk environments. Rather than acting only as a chatbot in a kiosk or browser window, it combines **speech, on-screen feedback, gestures, and visual state signalling** to create a more approachable and legible support experience.

This repository accompanies the official BeepBoop ICSR (International Conference on Social Robotics) 2026 paper and project materials.

---

## Key Contributions

- **Low-cost social robot platform** co-designed for deployment in university service environments.
- **LLM-driven helpdesk conversational framework** grounded in university documentation.
- **Short-term session memory** to support brief multi-turn interactions.
- **Transparent multimodal state signalling** to help users understand when the system is listening, thinking, speaking, or recovering from failure.
- **Deployment-led case study** evaluating the robot in a real university Tech Hub setting.

---

## Methodology

BeepBoop combines embodied interaction design with a retrieval-grounded conversational pipeline tailored for institutional support.

### 1. Robot Design
The robot was designed to be:
- **Approachable**, with a compact and stylised appearance
- **Designed for public-facing use**, with a compact chassis and replaceable components
- **Affordable and manufacturable**, using a modular 3D-printed chassis
- **Maintainable**, allowing easier repair and replacement of components
- **Interactive**, through facial display states, gestures, speaker tracking, and multimodal communication

<p align="center">
  <img src="readmefiles/BeepBoop_Cad.png" alt="Annotated CAD model of BeepBoop" width="850"/>
</p>
<p align="center"><em>Figure A. Annotated CAD model of the robot, illustrating the modular structural partitioning.</em></p>

### 2. Robot Facial Expressions

The robot uses visual facial states to communicate internal system status and improve interaction legibility.

<p align="center">
  <img src="readmefiles/sleep.png" alt="Sleeping state" width="22%"/>
  <img src="readmefiles/idle.png" alt="Idle state" width="22%"/>
  <img src="readmefiles/listen.png" alt="Listening state" width="22%"/>
  <img src="readmefiles/error.png" alt="Error state" width="22%"/>
</p>
<p align="center"><em>Figure B. Examples of the robot facial expressions: sleeping, idle, listening, and error.</em></p>

### 3. LLM-Driven Conversational Framework

The system integrates:
- **Speech input**
- **Vision-based presence cues**
- **Tablet/UI input**
- **Retrieval-Augmented Generation (RAG)**
- **Session-bounded memory**
- **Finite-state interaction control**
- **Multimodal output**, including speech, display text, facial expressions, LED cues, and motion

<p align="center">
  <img src="readmefiles/Interaction_Digram.png" alt="Conversational framework architecture" width="900"/>
</p>
<p align="center"><em>Figure C. Conversational framework architecture. Multimodal inputs are routed through interaction-state control and retrieval-augmented generation with session memory, producing multimodal outputs displayed on a social robot.</em></p>

### 4. Evaluation

The project reports:
- **Question answering evaluation** using reference-answer and context-based metrics
- **Deployment at the Tech Hub**
- **Subjective user evaluation**
- **Latency analysis**
- **Perception analysis**, including usability, friendliness, response speed, and interaction quality

---

## Results

### Question Answering Performance

The report evaluates the system on **135 question-reference pairs** commonly handled by the university helpdesk, comparing a baseline LLM configuration without retrieval against the retrieval-grounded version.

The retrieval-grounded system improves answer quality across lexical, semantic, and factual metrics, including:
- Higher **BLEU**, **chrF**, and **ROUGE**
- Higher **semantic similarity**
- Stronger **answer accuracy**
- High **faithfulness** to retrieved evidence

### Deployment Findings

A field study was conducted at the **iSolutions Tech Hub** with **40 participants**, including students, staff, and visitors.

Reported findings include:
- **Mean response latency:** 5.45 s  
- **Median response latency:** 3.31 s  
- **SUS score:** 77.94, indicating good-to-excellent usability

The study highlights that **transparent robot back-channelling behaviours** helped users tolerate latency by making the robot’s internal processing state visible and socially legible.

<p align="center">
  <img src="readmefiles/Zaib_Techhub.png" alt="Human robot interaction" width="23%"/>
  <img src="readmefiles/chathistory.png" alt="Tablet communication" width="23%"/>
  <img src="readmefiles/20260303_11h54m31s_grim.png" alt="Verbal communication" width="23%"/>
  <img src="readmefiles/cleanbeepboo.png" alt="Facial and gesture communication" width="23%"/>
</p>
<p align="center"><em>Figure D. Interaction examples at iSolutions Tech Hub: human-robot interaction, tablet communication, verbal communication, and facial and gesture communication.</em></p>

### Latency and User Evaluation

<p align="center">
  <img src="readmefiles/latency_histogram3.png" alt="Latency histogram" width="48%"/>
  <img src="readmefiles/latency_scatter3.png" alt="Latency scatter plot" width="48%"/>
</p>
<p align="center"><em>Figure E1. Distribution of response latencies and relationship between response length and latency.</em></p>

<p align="center">
  <img src="readmefiles/demographic-impression.png" alt="Interaction experience results" width="70%"/>
</p>
<p align="center"><em>Figure E2. Users' interaction experience with the robot’s key functions and overall usability.</em></p>

<p align="center">
  <img src="readmefiles/Correlation_Matrix.png" alt="Correlation matrix" width="70%"/>
</p>
<p align="center"><em>Figure E3. Pearson correlation matrix of subjective questionnaire metrics.</em></p>

<p align="center">
  <img src="readmefiles/Combined_Survey_Results.png" alt="Survey results" width="70%"/>
</p>
<p align="center"><em>Figure E4. Questionnaire results, including favourite interaction aspects and perceived answer completeness.</em></p>

---

## Project Highlights

- Retrieval-grounded university helpdesk Q&A
- Short-turn conversational memory
- Screen-based facial expressions and state feedback
- Gesture-based non-verbal communication
- Active speaker tracking
- Low-cost robot architecture for practical institutional deployment
- Real-world evaluation in a university support setting

---

## Repository Contents

- [ICSR 2026 paper](docs/ICSR2026_BeepBoop.pdf)
- Source code for the robot and conversational system
- System architecture documentation
- Hardware and software implementation assets
- Evaluation plots, images, and demo resources

---

## Setup

The application requires Python and an API key for its configured model provider. It currently uses Google Gemini; switching to another provider also requires updating the model and embedding configuration in `app/ai/llm.py`. Copy `.env.example` to `.env` and add `GOOGLE_API_KEY` for Google Gemini.

Create an environment, install the project dependencies, and start the application:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e .
python -m app.main
```

On Windows, activate the environment with `.venv\Scripts\Activate.ps1` instead of the `source` command.

Set `HOME_TESTING=True` in `.env` to run without the robot's motor, camera, and sensor hardware. Hardware mode requires a compatible Raspberry Pi setup with Picamera2/libcamera, MediaPipe, and the robot peripherals configured. Those platform-specific dependencies are not installed by the Python command above.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.

---


## Demo Video

<p align="center">
  <a href="https://youtu.be/hlgGSiGESf0">
    <img src="readmefiles/demovideo.png" alt="BeepBoop demo video thumbnail" width="800"/>
  </a>
</p>
<p align="center">
  <a href="https://youtu.be/hlgGSiGESf0"><strong>Watch the BeepBoop Demo Video on YouTube</strong></a>
</p>

---

