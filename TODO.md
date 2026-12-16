# TODO

## Data Import & Export (next up)
- [x] **Diary export to XML** — readable file that this app's diary import can load back, so a backup never depends on the database key.
- [ ] **User info export to XML** — separate file from the diary.
- [ ] **User info import from XML**

## Chart Points to Add
- [x] North and South Nodes
- [x] Ascendant (ASC) and Descendant (DSC)
- [x] IC (Imum Coeli) and MC (Midheaven)

## Aspect Web
- [ ] **Aspect symbols at line midpoints** — draw the standard aspect glyph (☌ conjunction, ☍ opposition, △ trine, □ square, ⚹ sextile) at the midpoint of each aspect line in the web
- [ ] **Aspect symbols on transit-to-natal lines** — same glyphs at midpoints of the dashed transit aspect lines
- [ ] **Aspect symbol key** — a legend panel or overlay mapping each symbol to its name and meaning

## Animations
- [ ] **Hover glow pulse** on planets/signs — `QTimer` driving a sine-wave alpha value
- [ ] **Hover glow effect** — tried multi-layer bloom (redrawing glyph at larger sizes with decreasing alpha); wasn't striking enough. Needs a different approach — maybe `QGraphicsEffect`, offscreen render + blur, or something else entirely.
- [ ] **Chart load fade-in** — opacity animating from 0 to 1 when chart data arrives
- [ ] **Smooth ring reveal** — rings drawing in sequentially on load
- [ ] **Transit planet entry** — when transits are added, planets arc into position

## Maybe Consider
- [ ] **Aspect line hover tooltips** — mouse-over an aspect line (or conjunction arc) shows a description of that pairing's meaning. Hit detection needs distance-from-segment math (~5-8px tolerance; arcs can be tested radially). Content options: (a) static lookup table of planet-pair themes × aspect type, (b) live Claude API call per hover (richer but laggy), or (c) hybrid — pre-written planet-pair themes templated with aspect language. Validate UX with static table first, then optionally upgrade to live generation.
- [ ] **Constellation overlay on outer ring** — add a toggleable layer that draws the real zodiac constellations around the wheel. Source options:
    - **HYG v3 database** (public domain CSV, ~120k stars with RA/Dec/magnitude/constellation ID). Filter to mag ≤ 5 within the 12 zodiac constellations, convert J2000 RA/Dec → ecliptic longitude/latitude via Skyfield, render stars sized by magnitude. Connect stick figures using Stellarium's `constellationship.fab` (CC-licensed line pairs by HIP number).
    - **Decorative engravings** — Hevelius's *Uranographia* (1690) or Bode's *Uranographia* (1801), both public domain on Wikimedia Commons. Drop one image per sign at the 15° midpoint; purely ornamental, no real positions.
    - **Stellarium constellation art** — CC BY-SA 4.0 modern artwork from their `skycultures/` directory.
    - **NASA Tycho all-sky mosaic** — public domain but equirectangular projection, would need crop+warp to a ring.
    Tradeoffs for HYG approach: constellations span ~30° of ecliptic latitude, so you need a radial band (lat → radius) rather than a single ring, or accept squashed shapes. Also: in tropical mode the real constellation Aries sits ~24° into Pisces sign (precession). Treat the ring as an astronomical reference layer, not aligned to the labeled signs. Probably most natural as the most decorative option (Hevelius engravings per sign) unless we want the astronomy lesson.

## Time & Info Controls
- [ ] **Natal info readout** — show name, birthplace, birthdate/time, lat/lon, and timezone somewhere visible (header bar above the chart or sidebar panel).
- [ ] **Current transits list** — sorted list of active transit-to-natal aspects with orbs. The existing table shows transit *positions*; this should surface the actual aspects.
- [ ] **Current date display** — prominently show the date the displayed transits are computed for (defaults to "now" but changes when scrubbing time).
- [ ] **Play forward / play backward** — buttons that step transits through time (e.g. 1 day per tick, configurable rate). Re-fetches transits at the new date and animates positions.
- [ ] **Custom date input** — a date/time picker or text box to jump transits to any date.

## Packaging & Distribution
- [x] **Toolchain-free AppImage + self-update** — ships as a single self-contained `Pythia-x86_64.AppImage` (PyInstaller → appimagetool), built and published to GitHub Releases by CI on a `vX.Y.Z` tag push. The in-app updater checks the Releases API, prompts, downloads, and swaps in place. (Retired the earlier git-pull/`install.sh` approach.)
- [ ] **Threaded download with a real progress UI** — the in-app update download (`_maybe_update` in `app/frontend/main.py`) currently runs synchronously on the Qt main thread behind a static "Downloading…" `QSplashScreen`, so the ~150 MB AppImage download **freezes the UI** with no live progress and no cancel until it finishes. Finite `httpx` timeouts (connect 10s / read 30s in `updater.apply_update`) already prevent an indefinite hang, so this is UX polish, not a correctness gap — do it if updates ever feel janky. Plan: move the download into a `QThread` worker (reuse the existing `app/frontend/workers/` pattern), stream bytes, and emit progress signals to a `QProgressDialog` showing %/MB plus a Cancel button. `apply_update` already streams in chunks and knows `written` vs the asset's `expected` size, so it can report progress with minimal change; have it accept a progress callback (or split the download into the worker and keep the verify/swap in `updater`).
- [ ] **Centralize theme colors + fix `APP_AUTHOR`** — the dark-theme hex colors (`#0d0d1a`, `#1a1a2e`, `#16213e`, `#aaaaff`, `#e0e0e0`, `#7070aa`, …) are duplicated as string literals across `app/frontend/main.py` (palette + global stylesheet), `app/frontend/widgets/about_dialog.py`, and several other widgets, so re-theming means hunting them down everywhere. Extract a single source — e.g. `app/frontend/theme.py` with named constants (`BG`, `PANEL`, `ACCENT`, `TEXT`, …) and/or a shared QSS string — and reference it from the palette, stylesheet, and per-widget styles. Cosmetic and broad (touches many widgets), so do it as a dedicated pass. While there: `app/common/paths.py` sets `_APP_AUTHOR == _APP_NAME` (`"Pythia"`); harmless on Linux (platformdirs ignores author there) but would nest `Pythia/Pythia/...` on Windows/macOS if ever shipped — give it a distinct author or drop it.

## Consult Chat
- [ ] **Get qwen2.5 to answer more briefly** — the Consult chat still throws walls of text (qwen3 was worse; qwen2.5:14b is better but still over-long, sometimes with markdown headings/emoji despite the prompt forbidding them). Already in place: firm `CHAT_SYSTEM_PROMPT` (brief, no headings/emoji, English-only), `think=False` for the chat Ollama call, anti-loop sampling (`repeat_penalty`/`temperature`/`top_p`), few-shot priming (`CHAT_FEWSHOT`), and `trim_to_last_sentence()` — all in `app/frontend/services/llm_client.py`. The hard `num_predict` cap was removed (chopped replies mid-thought). Next levers to try: (a) shorten the `CHAT_FEWSHOT` example to ~2 sentences (models anchor hard on its length); (b) a brute-force client-side post-processor that strips markdown/emoji and keeps the first ~3–4 sentences (guaranteed brief but lossy); (c) test other local instruct models (mistral-nemo:12b, gemma2:9b, llama3.1:8b); (d) route chat to Claude/OpenAI (Settings → AI Interpreter) which obeys the brevity prompt reliably. Local instruct models have a real ceiling on honoring style/length constraints.

## Framework & Licensing
- [ ] **Convert the frontend from PyQt6 to PySide6** — PyQt6 (Riverbank) is **GPL v3 or paid commercial license only** (no LGPL option), so a closed-source *sellable* build of Pythia would require either open-sourcing the whole app under GPL or buying a commercial PyQt license. **PySide6** is the official Qt-for-Python binding from The Qt Company, wraps the **identical Qt 6 framework** (so zero loss of capability — same widgets, `QPropertyAnimation`, `QGraphicsEffect`, custom `QPainter`, all of it), and is **LGPL v3**, which permits shipping a **closed-source, commercial** product as long as the Qt libs stay replaceable (PyInstaller already does this) and the license notices are included. The PyQt6 → PySide6 API is ~95% identical; the migration is mostly mechanical. Scope to cover: (a) swap `from PyQt6...` imports to `PySide6` across `app/frontend/` (widgets, workers, main, main_window); (b) signal/slot idiom differences — PyQt's `pyqtSignal`/`pyqtSlot` become `Signal`/`Slot`; (c) enum access (both are scoped in Qt6, so largely compatible, but verify); (d) `exec()` vs `exec_()` and any `.toPython()`/`QVariant` edges; (e) update `pyproject.toml` dependency (`pyqt6` → `pyside6`) and the PyInstaller spec/hidden-imports in `packaging/pythia.spec`; (f) re-run the full pytest + pytest-qt suite and do a manual smoke test of every view. Also revisit the `license = "MIT"` field in `pyproject.toml` — currently the distributed AppImage bundles GPL PyQt6, so the shipped work is effectively GPL-bound regardless of the MIT label; PySide6 + LGPL resolves this for a sellable product. (If leadership ever wants *zero* copyleft obligations even under LGPL, the fallback is a Qt commercial license, or a rewrite onto an MIT/BSD toolkit — but PySide6 is the low-effort, full-capability path.)

## Database
- [ ] **Adopt Alembic for schema migrations** — `init_db()` in `app/common/database.py` migrates by hand: lists of `ALTER TABLE ... ADD COLUMN` statements tried on every startup, with "duplicate column" errors swallowed. That can only add columns; it can't change a type, nullability or constraint, rename or drop anything, or migrate data, and nothing records which schema version a database is on. No release has shipped yet, so start Alembic with a baseline revision matching the current models and drop the hand-rolled lists (existing dev databases: `alembic stamp head`). Things to get right:
    - **Use the app's engine.** `env.py` must take `app.common.database.engine` (SQLCipher, key from the keyring) rather than a URL in `alembic.ini`, or Alembic would open a different, unencrypted database.
    - **SQLite needs batch mode** (`render_as_batch=True`) for anything beyond adding a column.
    - **Run upgrades from `init_db()`** via `alembic.command.upgrade(cfg, "head")`, after `_encrypt_plaintext_db()`, so the frozen app migrates itself at startup. Users never run the CLI.
    - **Bundle it**: add `alembic` to the dependencies; add the migrations directory to `datas` and Alembic's hidden imports to `packaging/pythia.spec`; extend `--selftest` to run the upgrade on its temp database so CI catches a bundle missing them.
    - **Tests**: `tests/test_init_db.py` already runs `init_db()` against a temp SQLCipher database, so point it at the Alembic path. Add a check that the models and the migration head agree (autogenerate yields an empty diff). Its blind spots (server defaults, some constraint changes) are worth a comment where the check lives.
    - **Enforce foreign keys** — SQLite ignores the `user_id` / `location_id` foreign keys unless each connection runs `PRAGMA foreign_keys=ON`, which `_connect()` doesn't. That's why deleting a user left their diary, chat and consult cache behind until `delete_user` started removing them by hand. Turn it on as part of the baseline:
        - First, find and delete the orphans already in the database: rows in `diary_entries`, `chat_messages`, `consult_cache`, `user_settings` and `natal_charts` whose `user_id` has no `user_data` row, and diary `location_id` / `destination_id` values with no `locations` row (null those rather than delete the entry). Review the counts before deleting; it's diary text.
        - Then add the PRAGMA in `_connect()` (and in the test engine in `tests/conftest.py`, so tests enforce the same rules) and give the foreign keys `ON DELETE CASCADE` (`SET NULL` for locations) in the models and the baseline. `delete_user`'s explicit deletes can then go.
        - Note: batch mode rebuilds a table by copying it, which must happen with foreign keys off, and SQLite ignores `PRAGMA foreign_keys` inside a transaction. So `env.py` should turn them off on its connection *before* the migration transaction begins, then run `PRAGMA foreign_key_check` after the upgrade and fail if it reports anything.

## Code Quality
- [ ] **Discuss: eager view loading at startup** — `MainWindow` instantiates all 6 views and calls `load()` on each at startup, firing parallel API requests even for views the user hasn't visited. Evaluate lazy-loading (create/load a view on first navigation) to speed up startup and avoid unnecessary requests on slow backends.
