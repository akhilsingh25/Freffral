# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Backend
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000

# Run a single test script
python test_get_connections.py
python test_profile.py

# CSV import quick test
python ../test_csv.py
```

No test runner or linter configured. No frontend build step — vanilla HTML/JS/CSS served as static files by FastAPI.

## Architecture

**Freffral** — find referrals from your LinkedIn network, scored by confidence (0-100).

### Data flow
```
LinkedIn CSV / LinkedIn API  →  SQLite (SQLModel)  →  Scoring engine  →  API  →  Vanilla JS frontend
```

### Backend (`backend/`)

- **`main.py`** — FastAPI app. Routes: `/api/import/csv`, `/api/profile`, `/api/search/company`, `/api/search/job-url`, `/api/connections`, `/api/companies`, `/api/stats`, plus all `/api/linkedin/*` routes. Serves frontend from `../frontend/` via `StaticFiles` mount at `/`.
- **`models.py`** — SQLModel tables: `Connection` (people in network, L1/L2), `Company`, `Education`, `WorkHistory`, `MutualConnection`, `ReferralScore` (cached scores), `UserProfile`.
- **`database.py`** — SQLite at `data/freffral.db`, auto-created. Uses SQLModel `create_engine` + session-per-request via `Depends(get_session)`.
- **`importers/csv_importer.py`** — Parses LinkedIn CSV export. Skips leading "Notes:" lines by finding header row. `normalize_company()` strips punctuation/suffixes for fuzzy matching.
- **`importers/linkedin_api_client.py`** — Wraps `linkedin-api` or `open-linkedin-api` (auto-detected). Cookie-based auth (preferred) or email/password. Module-level `_api_instance` singleton. Provides `enrich_connection()`, `import_l1_connections_from_api()`, `search_company_employees()`.
- **`importers/linkedin_login.py`** — Opens Chromium via Playwright for browser-based LinkedIn login. Polls for `li_at` cookie. Runs in daemon thread. State tracked in module-level `_login_state` dict.
- **`scoring/scorer.py`** — Weighted composite scoring (layer 30%, college 20%, company overlap 20%, mutual 15%, role 10%, recency 5%). Uses `rapidfuzz` for fuzzy school/company matching. `find_referrers()` is the main entry point.
- **`parsers/job_parser.py`** — Extracts company/role from job posting URLs. Supports LinkedIn, Lever, Greenhouse, Ashby, plus generic page scraping (og:meta, JSON-LD).

### Frontend (`frontend/`)

- **`index.html`** — Single-page app. 4 views: Search (company/job-url tabs + L2 Discovery tab), Connections, Import Data, Profile.
- **`js/app.js`** — No framework. Fetches `/api/*` endpoints. Auto-suggest via Clearbit API. Renders referrer cards with SVG score rings. Handles CSV drag-and-drop upload. Polls LinkedIn browser login status every 2s.
- **`css/style.css`** — Dark theme with CSS custom properties. Glassmorphism accents. Responsive at 768px breakpoint.

### Key design choices

- Company matching uses `normalize_company()` (lowercase, strip punctuation/suffixes) + `rapidfuzz.token_sort_ratio` for fuzzy search.
- Education/experience stored as JSON strings on `Connection` AND as normalized `Education`/`WorkHistory` rows (dual storage for flexibility vs. queryability).
- LinkedIn API uses a module-level singleton (`_api_instance`) — not thread-safe. All routes that use it access the same instance.
- LinkedIn login is stateful: browser opens in background thread, frontend polls `/api/linkedin/login-status`, then calls `/api/linkedin/login-complete` to capture cookies.
- DB path: `data/freffral.db` (relative to repo root, computed in `database.py`).
