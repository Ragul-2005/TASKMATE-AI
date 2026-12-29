# TASKMATE AI

<div align="center">

<img src="./assets/taskmate-ai-banner.gif"
     alt="TASKMATE AI — turn intentions into completed tasks"
     width="100%">

### Turn intentions into completed tasks

An AI-powered productivity assistant for planning, focus, and follow-through.
Built for the **Sarvam AI Year-End Hackathon 2026**.

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.1-000000?logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![SQLite and PostgreSQL](https://img.shields.io/badge/Database-SQLite%20%7C%20PostgreSQL-4169E1?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Sarvam AI](https://img.shields.io/badge/AI-Sarvam-8055F5)](https://www.sarvam.ai/)
[![Progressive Web App](https://img.shields.io/badge/App-Installable%20PWA-5A0FC8)](https://web.dev/progressive-web-apps/)

</div>

---

## At a glance

TASKMATE AI helps you turn a goal into a practical plan, choose what to work on
next, and keep your progress in one place. It combines everyday productivity
tools with Sarvam AI's language, speech, translation, and decision APIs.

- **Plan:** Turn a goal into actionable tasks.
- **Prioritize:** Ask Prism to recommend a task for the time you have.
- **Focus:** Track tasks, deadlines, streaks, and focused work.
- **Connect:** See friends' availability and chat with them.
- **Use your language:** Speak, translate, transliterate, and chat with
  supported Indian languages.

### Contents

- [Features](#features)
- [Sarvam products used](#sarvam-products-used)
- [Technology](#technology)
- [Run locally](#run-locally)
- [Tests](#tests)
- [Deploy to Render](#deploy-to-render)
- [Security](#security)
- [Project structure](#project-structure)
- [What's next](#whats-next)

## Features

### Plan and complete tasks

- Create, edit, complete, reopen, and delete tasks.
- Set a priority, deadline, and estimated duration.
- Generate an actionable task plan from a goal.
- Preview overdue-task rescheduling suggestions before applying them.
- Review assigned and completed work on the calendar.
- Track task streaks, achievements, and completed/pending totals.
- Use a 25-minute focus timer.

### AI assistants

- Ask TASKMATE AI to break a goal into tasks.
- Chat with a general-purpose assistant or ask questions about a specific task.
- Use voice input and spoken responses in supported languages.
- Transcribe longer recordings with Sarvam Dictate.
- Ask Prism to recommend a next task based on pending work and available focus
  time. Review the option probabilities and explanation; the recommendation
  does not change tasks automatically.

### Friends

- Add another registered account by email.
- See friends' online or last-seen status, or choose to appear offline.
- Click a friend's name to open a private, persistent chat.
- Friend presence refreshes every 30 seconds; inactive users appear offline
  after 90 seconds without a heartbeat.
- Chat messages refresh every 3 seconds while a conversation is open.

### Profile and installable app

- View profile details, task streaks, and achievements.
- Use the responsive dark interface on desktop and mobile.
- Install TASKMATE AI as a Progressive Web App (PWA).

## Sarvam products used

| Sarvam product | How TASKMATE AI uses it |
|---|---|
| **Sarvam 105B** | Creates structured task plans and powers general and task-specific assistant chats. |
| **Sarvam Prism — Decisions API** | Selects a next-task recommendation from pending tasks, including a defer option, with probabilities for the choices. |
| **Saaras** | Converts recorded speech to text for goal entry and chat. |
| **Bulbul** | Speaks assistant responses aloud. |
| **Sarvam Dictate** | Transcribes longer recordings into clean text. |
| **Mayura / Sarvam Translate** | Translates, transliterates, and detects the language of text. |

Sarvam calls are made from the Flask server. The API key is read from the
server's environment and is never placed in browser JavaScript.

## Technology

- **Frontend:** HTML5, CSS3, and vanilla JavaScript
- **Backend:** Python 3.10+ and Flask
- **Authentication:** Flask sessions, Werkzeug password hashing, and CSRF
  protection
- **Database:** SQLite for local development; PostgreSQL for Render
- **AI services:** Sarvam Python SDK (`sarvamai`)
- **PWA:** Web App Manifest and service worker

No React, Node.js, Bootstrap, or frontend framework is required.

## Run locally

### Prerequisites

- Python 3.10 or later
- Git
- A Sarvam API key for AI, speech, translation, and Prism features

The basic app can start without a Sarvam key, but Sarvam-powered features need
one configured on the server.

### 1. Get the code and create a virtual environment

In PowerShell:

```powershell
git clone https://github.com/Ragul-2005/TASKMATE-AI.git
Set-Location TASKMATE-AI
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell prevents environment activation:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

If the `py` launcher is not installed, install Python 3.10+ and ensure the
Python launcher or installation is available in your terminal.

### 2. Install dependencies

```powershell
python -m pip install -r requirements.txt
```

### 3. Configure local environment

```powershell
Copy-Item .env.example .env
```

Edit `.env` on your computer. Set a unique secret and your own Sarvam API key:

```env
SECRET_KEY=<a-long-random-secret>
DATABASE_PATH=database/taskmate.db
DATABASE_URL=
COOKIE_SECURE=false
SARVAM_API_KEY=<your-sarvam-api-key>
SARVAM_MODEL=sarvam-105b
```

Keep `.env` private and out of Git. Do not paste real keys or passwords into
source code, README examples, screenshots, or commits.

### 4. Start the app

```powershell
python app.py
```

Open [http://127.0.0.1:5000/login](http://127.0.0.1:5000/login). The SQLite
database is initialized automatically.

## Tests

Run the test suite from the repository root:

```powershell
python -m unittest discover -s tests -v
```

Tests cover authentication, guest access, task management, calendar and streak
behavior, rescheduling, friends and private chat, Sarvam endpoints and services,
translation, and voice features. External Sarvam calls are mocked in tests;
configure a real API key to use those services interactively.

## Deploy to Render

This repository includes a Render Blueprint in [`render.yaml`](./render.yaml).

1. Create a Blueprint in Render and connect this GitHub repository.
2. Review the services and PostgreSQL database defined in `render.yaml`.
3. Add `SARVAM_API_KEY` in the Render dashboard; do not commit it.
4. Deploy and check `https://<your-render-service>/api/health`.

The production configuration uses PostgreSQL through `DATABASE_URL`, Gunicorn,
HTTPS cookies, and automatic deploys from the connected branch.

## Security

- Passwords are stored as Werkzeug password hashes, never as plain text.
- Session cookies are HTTP-only and use `SameSite=Lax`; production enables
  secure cookies over HTTPS.
- CSRF tokens protect state-changing requests.
- Sarvam credentials stay on the server and are loaded from environment
  variables.
- `.env`, local databases, and Python virtual environments are excluded from
  Git.

Before making a repository public, check tracked files and commit history for
secrets. If a key was ever committed, revoke/rotate it with its provider;
removing it from the latest commit alone is not enough.

## Project structure

```text
TASKMATE-AI/
├── app.py                    # Flask app factory and service registration
├── auth.py                   # Login, registration, sessions, protected pages
├── ai.py                     # Sarvam-related HTTP endpoints
├── tasks.py                  # Task APIs, calendar, streaks, rescheduling
├── friends.py                # Friends, presence, and private messages
├── database/
│   ├── db.py                 # SQLite/PostgreSQL schemas and connections
│   └── models.py             # User, task, and chat data operations
├── services/
│   ├── sarvam.py             # Sarvam AI, speech, translation, and decisions
│   ├── rescheduling.py       # Overdue-task scheduling logic
│   └── streak.py             # Task-streak calculations
├── templates/                # Flask-rendered HTML pages
├── static/
│   ├── css/                  # Responsive page styles
│   ├── js/                   # Browser interactions
│   ├── icons/
│   ├── manifest.webmanifest
│   └── sw.js                 # PWA service worker
├── tests/
│   └── test_auth.py          # App and API tests
├── .env.example              # Safe environment-variable template
└── requirements.txt
```

## What's next

- Finish forgot-password email delivery and the secure reset flow.
- Add offline task synchronization.

---

<div align="center">

**TASKMATE AI** · Small steps. Big progress.

Built for the Sarvam AI Year-End Hackathon 2026.

</div>
