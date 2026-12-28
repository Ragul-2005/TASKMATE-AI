# TASKMATE AI

<div align="center">

<img src="./assets/taskmate-ai-banner.gif"
     alt="TASKMATE AI animated title banner"
     width="100%">

### Turn intentions into completed tasks

An AI-powered, mobile-first productivity assistant built for the
**Sarvam AI Year-End Hackathon 2026**.

[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.1-000000?logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![SQLite](https://img.shields.io/badge/SQLite-Database-003B57?logo=sqlite&logoColor=white)](https://sqlite.org/)
[![PWA](https://img.shields.io/badge/PWA-Installable-5A0FC8)](https://web.dev/progressive-web-apps/)
[![Sarvam AI](https://img.shields.io/badge/Sarvam-105B-8055F5)](https://www.sarvam.ai/)

</div>

---

## ✨ Overview

**TASKMATE AI** helps users overcome procrastination and turn everyday goals into manageable, prioritized actions.

Users can:

- Sign up, sign in, and manage a secure session
- Explore the application through a temporary guest account
- Add, edit, delete, prioritize, and complete tasks
- Set deadlines and estimated durations
- Generate structured task plans with **Sarvam 105B**
- Speak goals in Tamil or English with **Saaras**
- Ask contextual questions about any task
- Track completed and pending work
- Use a built-in focus timer
- View personal details and achievements
- Install the application as an Android-friendly PWA

---

## 🚀 Current Features

### Authentication

- Secure registration and login
- Werkzeug password hashing
- SQLite user storage
- Flask session management
- CSRF protection
- Remember-me support
- Protected dashboard routes
- Guest demo access
- Logout

### Task Management

- Persistent SQLite tasks
- Dedicated Tasks slide with Pending and Completed sections
- Calendar view for assigned and completed tasks
- Month navigation with date-level task details
- Back-to-dashboard navigation
- Dashboard preview limited to pending high-priority tasks
- Dashboard preview capped at three tasks
- “See more” navigation to the full Tasks slide
- Tasks slide arranged by High, Medium, and Low priority
- Add, edit, and delete
- Complete or reopen tasks
- Low, medium, and high priorities
- High → Medium → Low sorting across task sections
- Intelligent overdue-task rescheduling
- Daily available-time and planning-horizon controls
- Preview-before-apply reschedule proposals
- Explicit completion dates for revision history
- Deadlines
- Estimated minutes
- Live completed/pending statistics
- Temporary task storage for guest users

### Sarvam AI

- Server-side **Sarvam 105B** task planning
- Goal-to-task breakdown
- Automatic priority suggestions
- Estimated durations
- Structured JSON responses
- Generated tasks added to the dashboard
- Saaras Tamil/English speech-to-text
- Voice-to-text questions in contextual task chat
- Automatic Bulbul Tamil/English spoken responses
- General-purpose AI chat from the bottom AI icon
- Dedicated Mayura translation, transliteration, and language detection
- Full 23-language Sarvam-Translate support
- Server-side chat history to keep browser cookies small
- Tamil, Hindi, Malayalam, Kannada, Telugu, and English voice support
- Sarvam Dictate long-recording transcription
- Detected voice language automatically controls AI and speech responses
- Microphone recording with auto-detect, Tamil, and English modes
- Contextual task assistant for each broken-down task
- Ask doubts, request examples, or get simpler explanations
- Tamil and English conversation support
- API key kept out of frontend code

### Dashboard & PWA

- Personalized welcome
- High-priority task preview
- Dedicated Tasks slide
- AI assistant section
- 25-minute focus timer
- Profile panel with personal details
- Profile streak with current/longest streak and monthly calendar
- Dedicated Friends tab with email-based adding, online/last-seen status, and an appear-offline option
- Private, persistent direct messages opened by clicking a friend's name
- Friends see online status after a 30-second heartbeat; inactive users appear offline after 90 seconds
- Achievement tracking
- Mobile-first dark interface
- Desktop website layout with sidebar navigation
- Responsive mobile fallback for smaller screens
- Web App Manifest and service worker

---

## 🧱 Technology

| Area | Technology |
|---|---|
| Backend | Python + Flask |
| Database | SQLite (local) / PostgreSQL (production) |
| Authentication | Flask sessions + Werkzeug hashing |
| AI | Sarvam 105B via `sarvamai` |
| Frontend | HTML5, CSS3, JavaScript |
| PWA | Web App Manifest + Service Worker |

No React, Node.js, Bootstrap, or frontend framework is used.

For local development, TASKMATE uses SQLite. On Render, `DATABASE_URL`
connects the application to a persistent PostgreSQL database.

---

## 📁 Project Structure

```text
TaskMate_AI/
├── app.py                  # Flask application factory
├── auth.py                 # Authentication routes and session protection
├── friends.py              # Friend connections and private online presence
├── ai.py                   # Sarvam AI API endpoint
├── tasks.py                # Task API and validation
├── services/
│   ├── rescheduling.py     # Deadline and capacity scheduling
│   └── sarvam.py           # Sarvam SDK integration
├── assets/
│   └── taskmate-ai-banner.gif
├── database/
│   ├── db.py               # SQLite connection and schema
│   └── models.py           # User and task database operations
├── templates/
│   ├── login.html
│   ├── register.html
│   ├── forgot_password.html
│   ├── index.html
│   ├── friends.html
│   ├── tasks.html
│   ├── calendar.html
│   └── task_chat.html
├── static/
│   ├── css/
│   ├── js/
│   ├── icons/
│   ├── manifest.webmanifest
│   └── sw.js
├── tests/
│   └── test_auth.py
├── .env.example
├── .gitignore
└── requirements.txt
```

---

## ⚙️ Local Setup

### 1. Create a virtual environment

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### 2. Install dependencies

```powershell
python -m pip install -r requirements.txt
```

### 3. Configure environment variables

Copy the example file:

```powershell
Copy-Item .env.example .env
```

Edit `.env`:

```env
SECRET_KEY=replace-with-a-random-secret
DATABASE_PATH=database/taskmate.db
DATABASE_URL=
COOKIE_SECURE=false
SARVAM_API_KEY=your-sarvam-api-key
SARVAM_MODEL=sarvam-105b
```

> Never commit `.env` or expose the Sarvam API key in frontend code.

For PostgreSQL, set `DATABASE_URL` to a PostgreSQL connection string.
Leave it blank to use the local SQLite database.

### 4. Run the application

```powershell
python app.py
```

Open:

```text
http://127.0.0.1:5000/login
```

The SQLite database is created automatically.

---

## 🚀 Render Deployment

The repository includes a `render.yaml` Blueprint for deploying the Flask
application to Render.

1. Create a new Render Blueprint from this GitHub repository.
2. Select `render.yaml`.
3. Set the `SARVAM_API_KEY` environment variable in Render.
4. Deploy the service.
5. Verify:

   ```text
   https://<your-render-url>/api/health
   ```

The Render start command runs the application with Gunicorn.

> Render uses the linked PostgreSQL database for durable production user and
> task data. SQLite remains available for local development and tests.

---

## 🧪 Testing

Run the full test suite:

```powershell
python -m unittest discover -s tests -v
```

The tests cover:

- Protected dashboard access
- Registration, login, and logout
- Duplicate email handling
- Password hashing
- Guest access
- Authenticated task CRUD
- Guest task CRUD
- Intelligent rescheduling proposal and apply
- Calendar assigned/completed date view
- Profile streak summary and monthly calendar
- Sarvam plan endpoint
- Sarvam response parsing
- Saaras transcription service and endpoint
- Contextual task chat
- Priority ordering
- Tasks slide rendering
- Voice input template
- Streak calculation and endpoint

---

## 📱 Android Browser Testing

1. Connect the PC and Android phone to the same Wi-Fi.
2. Find the PC IPv4 address:

   ```powershell
   ipconfig
   ```

3. Run the Flask application.
4. Open this URL on Android:

   ```text
   http://<PC-IP>:5000/login
   ```

For local PWA testing with Android:

```powershell
adb reverse tcp:5000 tcp:5000
```

Then open:

```text
http://localhost:5000/login
```

---

## 🔐 Security Notes

- `.env` is excluded from Git
- Passwords are hashed with Werkzeug
- Session cookies are HTTP-only and SameSite=Lax
- CSRF tokens protect state-changing requests
- API keys remain on the server
- Database files are excluded from Git
- Production deployment should use HTTPS and `COOKIE_SECURE=true`

---

## 🗺️ Roadmap

- [x] Authentication and secure sessions
- [x] Mobile-first dashboard
- [x] Dedicated task slide with pending/completed sections
- [x] High-priority dashboard preview capped at three tasks
- [x] SQLite task management
- [x] PostgreSQL-ready production database adapter
- [x] Intelligent overdue-task rescheduling
- [x] Calendar assigned/completed task view
- [x] Sarvam 105B task planning
- [x] Contextual task chat with Sarvam 105B
- [x] General-purpose AI chat
- [x] Mayura translation and transliteration
- [x] Saaras Tamil/English speech-to-text
- [x] Voice-to-text contextual task chat
- [x] Automatic Bulbul text-to-speech responses
- [ ] Forgot-password email delivery and reset flow
- [ ] Tamil and English voice interaction
- [ ] Offline task synchronization
- [x] Render deployment configuration

---

## 🤝 Contributing

1. Create a feature branch.
2. Keep changes focused and tested.
3. Never commit secrets or generated database files.
4. Run the test suite before opening a pull request.

---

<div align="center">

**TASKMATE AI** — Small steps. Big progress.

Built for the Sarvam AI Year-End Hackathon 2026.

</div>
