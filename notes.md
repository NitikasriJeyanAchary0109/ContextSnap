### The Problem
Switching tasks makes developers lose their working state across two separate places: **git repo state** (branch, uncommitted changes, recent commits) and **open browser tabs** (plus their mental notes).

---

### How We Solve It (Technical Pipeline)
Instead of one monolithic tool, two thin clients send context into a single server-side pipeline:

1. **Capture Clients (Input):**
   - **CLI (`Typer`):** Reads local `git` state (`branch`, `HEAD` short hash, `git status --short`, last 5 commits, stash count) + `--note`.
   - **Chrome Extension (Manifest V3 JS):** Calls `chrome.tabs.query({currentWindow: true})` to grab open `url` and `title` pairs.
2. **Transport & API (`FastAPI` + `Uvicorn`):**
   - Both clients `POST /snapshots` with `Authorization: Bearer <api_key>` (CORS enabled for the extension origin).
   - `tabs` and `git` default to empty so either client can submit independently.
3. **Server-Side Gatekeeping (Trust Boundary):**
   - **Size & Schema:** Rejects bodies `> 200 KB` (`413`) and validates JSON with Pydantic (`core/schemas.py`).
   - **Auth & Ownership:** Hashes the Bearer token and checks `User.api_key_hash` (`401`). Derives `user_id` strictly on the server and enforces ownership (`403` if not owner, `404` if missing).
   - **Redaction:** Strips URL query strings and replaces secret patterns (`sk-`, `ghp_`, `AKIA`, `token=`, `password=`) in notes/URLs with `[REDACTED]` (skipping git commit hashes) before saving.
4. **Storage (`SQLAlchemy` + `SQLite`):**
   - Saves `User` and `Snapshot` rows in a local SQLite file (`tabs`, `git`, and `resume_card` stored as JSON columns).
5. **AI Layer (`ai/`):**
   - `POST /snapshots/{id}/resume-card` calls an LLM behind a provider interface (real API or a deterministic fake in tests) to summarize the snapshot into `resume_card` (`503` if unavailable).

---

### The End Products (What You Will Have Built)
1. **Backend API (`api/`, `core/`, `db/`):** Runnable via `uvicorn`, handling `POST /snapshots`, `GET /snapshots`, `GET /snapshots/{id}`, and `POST /snapshots/{id}/resume-card` with SQLite persistence.
2. **Installable CLI (`cli/`):** Installed via `pip install -e .`, providing `contextsnap save`, `list`, `show <id>`, and `create-user` (prints raw key once, stores only the hash).
3. **Chrome Extension (`extension/`):** Unpacked Manifest V3 extension with a *"Save context"* popup that POSTs open tabs to the API.
4. **AI Adapter (`ai/`):** Swappable LLM interface with a real provider and a fake test provider.
5. **Test Suite & Docs (`tests/`, `README.md`):** Automated `pytest` tests proving auth (`401`), ownership (`403`), missing resource (`404`), size limit (`413`), redaction, validation, and empty-list behavior.

---

### Milestone 1 Study Notes (Concepts & Q&A)

#### 1. Package Layout: Why `api/`, `core/`, `db/`, `cli/` are separate
- **Separation of concerns:** Each folder has one job (`api/` = HTTP routes, `core/` = schemas & redaction with no HTTP code, `db/` = SQLite/SQLAlchemy, `cli/` = Typer commands).
- **Why `__init__.py` stays empty instead of holding `main.py` code:**
  - `__init__.py` marks a folder as an importable Python **package** and runs automatically *every time* any file inside that folder is imported.
  - Putting app startup code in `__init__.py` causes unwanted side effects during tests and **circular imports** (File A imports File B while File B imports File A).
  - `api/main.py` is the explicit entry point (`uvicorn api.main:app --reload`).

#### 2. Tooling & Runtime (`uv`, `Uvicorn`, `FastAPI`)
- `uv init --bare --python 3.12`: Pins Python `3.12` (`.python-version`) and creates `pyproject.toml` without extra starter files.
- `uv add fastapi uvicorn`: Creates `.venv` (isolated project environment), installs packages, and pins exact versions in `uv.lock`.
- **`uvicorn`** = ASGI web server (listens on port `8000` for HTTP network traffic).
- **`fastapi`** = web framework (matches method + URL path to your Python route function using **IoC — Inversion of Control**).

#### 3. Why This Tech Stack?
- **User side:** Fast CLI (`Typer`) for terminal workflow; 1-click Chrome extension (`Manifest V3`) for open tabs; local SQLite for privacy; optional AI resume card for quick context recovery.
- **Tech side:** One language (Python) across API, core rules, and CLI; Pydantic validation + free `/docs`; SQLAlchemy **ORM** (Object-Relational Mapper) makes switching SQLite → PostgreSQL easy; Chrome requires JS; AI behind an interface allows free, offline fake providers in tests.

#### 4. Pydantic & `core/schemas.py` (Step 5 in the 9-step flow)
- **Pydantic (`BaseModel`)** is a runtime data validation and serialization library (similar to Jackson + Bean Validation in Java). It checks incoming JSON before your route runs and returns `422` if fields are missing or have the wrong type.
- **The 4 schema classes:**
  - `TabItem`: One item inside `"tabs"` (`url`, `title`).
  - `GitState`: The `"git"` object (`branch`, `head_commit`, `status_summary`, `recent_commits`, `stash_count`).
  - `SnapshotCreate`: Client input for `POST /snapshots` (`tabs` and `git` default to empty so CLI and extension can send independently).
  - `SnapshotOut`: Server response (same fields plus server-generated `id` and `created_at` so clients cannot fake IDs/timestamps and can fetch snapshots by ID later).

#### 5. Why `note: str | None = None` has `None` twice
- **Left of `=` (`str | None`) = Allowed types:** Says the field may hold a string **or** `None` (JSON `null`). Without `| None`, sending `{"note": null}` fails validation.
- **Right of `=` (`= None`) = Default value:** Says if the `"note"` key is missing completely from the JSON, automatically fill it with `None` instead of raising a "missing field" error.
- Together, `str | None = None` handles both `{"note": null}` and omitting `"note"` completely.

#### 6. Keyword Arguments (`field=value`) vs Java Setters
- In Java, you often make an empty object and call setters: `order = new CoffeeOrder(); order.setDrink("latte");`.
- In Python + Pydantic, you pass values **directly inside `(...)`** by field name (**keyword arguments**): `CoffeeOrder(drink="latte", cups=2)`.
- You can read fields from another object with dot notation (`order.drink`, `order.cups`) and pass them straight into the new object (`CoffeeReceipt(id=1, drink=order.drink, cups=order.cups)`).

---

### Bugs & Lessons Log
1. **Java semicolon in Python (`api/main.py` line 1):** Wrote `from fastapi import FastAPI;` → Python uses newlines, not `;`, to end statements.
2. **Manual route check inside handler (`api/main.py`):** Wrote `if (get('/health is working'))` inside `health()` → FastAPI already matched `@app.get('/health')` via **IoC** before calling `health()` (also Python `if` needs `:` and `get` was undefined). Visiting `/` gave `404 {"detail":"Not Found"}`; visiting `/health` gave `200 {"status":"ok"}`.
3. **Unimported `BaseModel` & missing `:` (`core/schemas.py`):** Used `BaseModel` before importing `from pydantic import BaseModel`, used example name `CoffeeOrder` without `:`, and missed `core/__init__.py` → Rename to `class TabItem(BaseModel):` with 4-space indented `url: str` and `title: str`.
4. **Misplaced fields, missing fields & case typo (`core/schemas.py`):**
   - Put `stash_count`, `recent_commits`, `note`, `created_at` inside `TabItem` (a tab only has `url` and `title`).
   - Forgot `tabs` and `git` inside `SnapshotCreate` (so incoming tabs/git data would be dropped).
   - Named `SnapShotOut` with capital `S` instead of `SnapshotOut` (Python names are **case-sensitive**).
5. **Wrong list element type & missing default in `SnapshotCreate` (`core/schemas.py`):**
   - Wrote `tabs: list[str] = []` instead of `list[TabItem] = []` → `"tabs"` holds `{url, title}` objects (`TabItem`), not plain strings.
   - Wrote `git: GitState | None` without `= None` → allows `null` if sent, but still forces the caller to include `"git"` instead of making it optional when omitted.
6. **Java-style constructor & missing `append`/`return` (`api/main.py`):**
   - Used `SnapshotOut` without importing it on line 1 (`NameError`).
   - Tried `snap = SnapshotOut()` followed by `snap.id = ...` (Java bean style) → Pydantic validates **all** required fields when `SnapshotOut(...)` is constructed, so pass `id=...`, `created_at=...`, and `**payload.model_dump()` inside the parentheses.
   - `created_at = ...` without `snap.` only makes a detached local variable.
   - Forgot `snapshots.append(snap)` and `return snap`, plus incomplete `def` on the `GET /snapshots` line (`SyntaxError`).
   - Style note: Python uses `snake_case` (`create_snapshot`), not Java `camelCase` (`createSnap`).
7. **Inherited fields missing in `SnapshotOut(...)` (`api/main.py`):**
   - Passed only `id` and `created_at` into `SnapshotOut(...)` → `ValidationError: project_name Field required`, because `SnapshotOut` inherits `project_name`, `note`, `tabs`, and `git` from `SnapshotCreate`. Pass all 4 fields from `payload` (`project_name=payload.project_name`, etc.) alongside `id` and `created_at`.
8. **Positional vs keyword arguments (`api/main.py` line 13):**
   - Wrote `created_at=..., payload.project_name, ...` → `SyntaxError: positional argument follows keyword argument`.
   - Values without `name=` are **positional arguments**; values with `name=value` are **keyword arguments**. Python never allows positional arguments after keyword arguments, and Pydantic `BaseModel` requires keyword arguments (`project_name=payload.project_name`, `note=payload.note`, etc.).
