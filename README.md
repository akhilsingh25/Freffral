# Freffral

**Find referrals from your LinkedIn network. Scored by confidence.**

Freffral maps your LinkedIn connections and scores them by referral likelihood. Upload your LinkedIn data, search for a company or paste a job URL, and get a ranked list of people in your network who can refer you — each with a confidence score (0–100).

## Why It's Helpful

- **Find referrers at target companies.** Search any company to see who in your network works there, ranked by referral strength. No more scrolling through LinkedIn guessing who might help.
- **Paste a job link, get your insiders.** Drop a LinkedIn, Lever, or Greenhouse job URL. Freffral extracts the company and role, then finds the best referrers in your network for that specific position.
- **Discover hidden 2nd-degree paths.** With LinkedIn API login, uncover friend-of-friend connections your direct network can introduce you to.

## Prerequisites

- Python 3.10+
- pip
- A LinkedIn account (free tier works)
- LinkedIn data export (CSV for connections, ZIP for profile enrichment)
- Optional: Chrome/Chromium — for LinkedIn API login to enable L2 discovery

## Quick Start

### 1. Install dependencies

```bash
cd backend
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Run the server

```bash
uvicorn main:app --reload --port 8000
```

### 3. Open in browser

Navigate to `http://localhost:8000`

### 4. Import your LinkedIn data

See [How to Export Your LinkedIn Data](#how-to-export-your-linkedin-data) below, then upload in the **Import Data** tab.

## How to Export Your LinkedIn Data

### Connections (CSV) — Required

1. Go to LinkedIn → **Settings & Privacy** → **Data Privacy**
2. Click **"Get a copy of your data"**
3. Select **"Connections"** → **Request archive**
4. LinkedIn emails you a download link (usually within 10 minutes)
5. Download the ZIP, extract `Connections.csv`
6. Upload it in the **Import Data** tab of Freffral
7. Optionally, fill in your **Profile** (education, past companies) to improve scoring accuracy

### Full Profile (ZIP) — Optional, Recommended

Export your full profile archive from the same LinkedIn data export page. Freffral parses your `Profile.csv`, `Positions.csv`, and `Education.csv` to auto-fill your profile. This improves scoring by matching your background against your connections.

## Features

- **Company Search** — Find who in your network works at a target company, ranked by confidence score
- **Job URL Parser** — Paste a job posting URL (LinkedIn, Lever, Greenhouse, Ashby) and get referrers automatically
- **Confidence Scoring (0–100)** — Composite score weighted across connection layer (30%), shared college (20%), company overlap (20%), mutual connections (15%), role match (10%), and recency (5%)
- **CSV Import** — Drag-and-drop LinkedIn CSV export
- **Profile Enrichment** — Auto-fill your education and work history from LinkedIn data export
- **LinkedIn API** — Optional browser-based login for deeper L2 network discovery (coming in v0.2)

## Project Structure

```
Freffral/
├── backend/
│   ├── main.py                     # FastAPI app + all routes
│   ├── models.py                   # Database models (SQLModel)
│   ├── database.py                 # SQLite setup
│   ├── requirements.txt
│   ├── importers/
│   │   ├── csv_importer.py         # LinkedIn CSV parser
│   │   ├── linkedin_profile_importer.py  # Profile ZIP parser
│   │   ├── linkedin_api_client.py  # LinkedIn API integration
│   │   └── linkedin_login.py       # Browser-based LinkedIn auth
│   ├── scoring/
│   │   └── scorer.py               # Confidence scoring engine
│   └── parsers/
│       └── job_parser.py           # Job URL parser (LinkedIn, Lever, etc.)
├── frontend/
│   ├── index.html                  # Single-page app
│   ├── css/style.css               # Dark theme, glassmorphism
│   └── js/app.js                   # Vanilla JS, no framework
├── data/                           # SQLite DB (auto-created at runtime)
└── README.md
```

## Roadmap

### v0.2 — LinkedIn API & L2 Discovery
- Import L1/L2 connections via LinkedIn API
- Browser-based LinkedIn login (Playwright)
- Friend-of-friend connection discovery
- Mutual connection scoring

### v0.3 — Network Visualization
- Force-directed graph of your referral network
- Referral path finder (shortest path to target)
- Heat map view by industry and location
- Company insights dashboard

### v0.4 — Scoring & Coverage
- Score explanations (breakdown of why a score was assigned)
- Workday job URL support
- Email/export of referral leads

## Tech Stack

- **Backend**: Python, FastAPI, SQLite (SQLModel), NetworkX
- **Frontend**: Vanilla JS, CSS custom properties (dark theme)
- **Scoring**: rapidfuzz for fuzzy matching, weighted composite algorithm
- **Data**: LinkedIn CSV export + optional LinkedIn API with browser-based auth

## License

MIT
