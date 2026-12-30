# ContextSnap: Technical Specification

## 1. Problem
Developers lose their working context when interrupted. Rebuilding open browser tabs,
terminal state, git branch and mental focus takes time. ContextSnap saves a snapshot
of that context so the user can resume quickly.

## 2. Goals (MVP)
- Save a snapshot of: browser tabs (URL + title), git state, and a free-text note.
- List and view a user's own snapshots.
- Users can only access their own snapshots.
- Optional: generate a short structured "resume card" from a snapshot using an LLM.

## 3. Out of scope (MVP)
- Capturing every shell command typed (needs shell hooks; later phase).
- Restoring tabs automatically (later phase).
- Reading page content (only URL and title are captured).
- Team sharing, mobile apps, cloud sync.

## 4. Components
| Component | Tech | Responsibility |
|---|---|---|
| CLI (`contextsnap`) | Python, Typer | Reads git state, sends snapshot to API |
| Browser extension | JavaScript, Chrome Manifest V3 | Reads open tabs, sends to API |
| API | Python, FastAPI | Auth, validation, save/read snapshots |
| Database | SQLite (MVP), PostgreSQL (later) | Stores users and snapshots |
| AI layer | Anthropic or OpenAI API, behind an interface | Turns a snapshot into a resume card |

Flow: CLI or extension → HTTP POST (with API key) → FastAPI validates → redacts
secrets → saves to DB → returns 201.

## 5. Data model
User
- id (int, PK)
- email (unique)
- api_key_hash (string; never store the raw key)
- created_at

Snapshot
- id (int, PK)
- user_id (FK → User, indexed)
- project_name (string)
- note (text, optional)
- tabs (JSON list of {url, title})
- git (JSON: branch, head_commit, status_summary, recent_commits[], stash_count)
- created_at (datetime)
- resume_card (JSON, nullable, filled by AI layer)

## 6. API
Auth: header `Authorization: Bearer <api_key>`

| Method | Path | Purpose | Success | Errors |
|---|---|---|---|---|
| POST | /snapshots | Create snapshot | 201 | 422 invalid body, 401 no/invalid key |
| GET | /snapshots | List own snapshots | 200 | 401 |
| GET | /snapshots/{id} | Get one snapshot | 200 | 401 no key, 403 not owner, 404 not found |
| POST | /snapshots/{id}/resume-card | Generate AI card | 200 | 401, 403, 404, 503 AI unavailable |

Rules:
- 401 = who are you (no or invalid key).
- 403 = you are known, but this snapshot is not yours.
- 404 = snapshot does not exist.
- Ownership is always checked on the server, never trusted from the client.

## 7. Privacy and security
- Redact before saving: anything matching token-like patterns (e.g. `sk-`, `ghp_`,
  `AKIA`, `password=`, `token=`, long hex or base64 strings) is replaced with `[REDACTED]`.
- Strip query strings from URLs by default (they often contain tokens).
- Store only hashed API keys.
- Limit body size (e.g. 200 KB) and number of tabs (e.g. 300).

## 8. CLI behaviour
- `contextsnap save [--note "..."]` reads the current repo: branch, HEAD short hash,
  `git status --short` summary, last 5 commits, stash count.
- `contextsnap list` and `contextsnap show <id>`.
- Config (API URL and key) stored in a local config file, not in the code.

## 9. Browser extension behaviour
- Button "Save context" in the popup.
- Reads `chrome.tabs.query({currentWindow: true})` for url and title.
- POSTs to the API with the stored API key.
- Needs CORS enabled on the API for the extension origin.

## 10. Milestones (build in order, each must work before the next)
1. API with in-memory storage: POST and GET /snapshots, tested in Postman or curl.
2. SQLite storage with SQLAlchemy: data survives restart.
3. Users and API keys: 401 and 403 behave correctly; tests prove user A cannot read user B's data.
4. Redaction and validation: tests with fake secrets prove they are removed.
5. CLI `save` and `list`: works in a real git repo.
6. Browser extension: saves tabs to the API.
7. AI resume card: behind an interface, with a fake provider used in tests.

## 11. Acceptance criteria
- All routes return the status codes in section 6.
- Automated tests cover: auth, ownership, redaction, validation, and the empty-list case.
- App runs with one command (`uvicorn` for the API, `pip install -e .` for the CLI).
- README includes architecture diagram, setup steps, and a list of what was built by hand.

## 12. Suggested structure
```
contextsnap/
  api/        FastAPI app, routes, dependencies
  core/       redaction, schemas, services (no HTTP code here)
  db/         SQLAlchemy models and session
  cli/        Typer commands
  ai/         AI interface + fake provider + real provider
  extension/  Chrome extension (manifest, popup, background script)
  tests/
  README.md
```