# CHANGES

## Summary
Implemented the requested 8 features in small steps. Existing 25 tests still pass (30 total after additions). Offline evaluation: **42/50 correct (84%)**, up from 32/40 baseline on the original 40 questions (the same 8 original misses remain; 10 new questions added).

## 1. Compare to a baseline
- **What:** `aggregate` and `performance` results now include a `baseline` comparison. Default reference is the median item (deterministic). User can pick another reference (UI select in result, or `baseline` in API).
- **How to try:** Ask “Calculate the average response time of each embedded system”. Open the “Baseline comparison” block and change the reference item.
- **Label:** Always shows `Compared within <dataset> (<source>). Results from one study, not a general rule.`
- **Direction:** Uses existing direction rules (lower is better for time/power/energy/latency; higher for speed/score/throughput). Unknown direction shows ratio only (no “better/faster”).
- **Limits:** Comparison is within the loaded dataset only; no external reference values. Performance baseline compares overall score (or first metric when score is unavailable).

## 2. Explain why
- **What:** Adds one cautious line after aggregate/performance answers when another numeric column differs between best and worst item.
- **Wording:** “Possible reason (may be related to, not proof of cause)…” with actual values from the same dataset.
- **How to try:** Ask “Calculate the average response time of each embedded system” (shows cpu_load_percent difference).
- **Limits:** Only numeric columns in the same dataset. No outside knowledge. Shows nothing when no other column differs or when best/worst cannot be determined.

## 3. Data quality report
- **What:** On upload, backend returns a quality report (missing values per column, duplicate rows, constant columns, mixed units, impossible readings). Rules: negative power/current/time/latency/energy/voltage/capacity/count/failures/total; percentages outside 0–100; temperature C outside -90..150; future timestamps.
- **Cleaned copy:** `POST /api/clean` creates a new dataset named `<name> (cleaned).csv` with selected fixes (drop duplicates, drop impossible rows, fill missing numeric with median or leave). Original file is never changed. A log reports exactly what changed.
- **UI:** Collapsible “Data quality report” panel after upload with checkboxes and “Create cleaned copy”.
- **Limits:** Impossible-reading rules are name-based heuristics; they may miss domain-specific issues. Cleaning applies to the uploaded raw file (re-read from DB). UI is English-only labels (minimal).

## 4. Charts the user picks
- **What:** Chart selector (Auto/bar/line/scatter/histogram/box plot). Whitelisted in code (`CHART_TYPES`).
- **Validation:** Unsupported type rejected. Scatter requires two numeric columns; if not suitable, returns a clear error suggesting bar chart.
- **How to try:** Choose “Line” or “Histogram” before asking an aggregate question.
- **Limits:** Chart type is fully wired for `aggregate`; other tools keep their default charts. The results table remains next to the chart. Alt text preserved.

## 5. Compare two files
- **What:** `POST /api/compare` compares two accessible datasets by a key column and numeric columns. Shows per-item means from both, difference (B-A), percent change, std/count, and flags items present in only one file.
- **How to try:** API example: `{"dataset_a":"microcontrollers","dataset_b":"embedded_systems","key":"microcontroller","columns":["latency_ms"]}` (after aligning names) or compare two uploaded runs with same key.
- **Limits:** Backend/tool implemented; no dedicated compare UI panel was added. With one value per item the response states difference may be noise. Repeated measurements show mean/std.

## 6. A "what-if" tool (battery life)
- **What:** New `battery_life` tool. Formula: `Battery life (hours) = capacity_mAh x usable_fraction / average_current_mA`. Defaults: 2000 mAh, 0.8 usable fraction.
- **Inputs:** Current column in mA, or power column in mW plus supply voltage entered in question (`at 5V`).
- **Output:** Shows formula, assumptions, estimate note (ignores sleep modes, battery aging, temperature), ranked table/chart.
- **How to try:** “Which IoT device lasts longest on a 2000 mAh battery at 5V?” or Arabic “ما هو جهاز إنترنت الأشياء الذي يدوم اطول على بطارية 2000 mAh عند 5V؟”
- **Limits:** Asks for clarification when voltage is missing for mW->mA conversion. Designed as a small whitelist-style tool (`battery_life`) so more formulas can be added later.

## 7. Saved questions
- **What:** SQLite `saved_questions` table + API: `GET /api/saved`, `POST /api/saved` (instructor only), `DELETE /api/saved/<id>` (instructor only).
- **Behavior:** Stores title, question, dataset, chart type. Students can list/fetch saved questions through API; running a question always uses current data and normal access rules (`datasets_for` + `/api/ask`).
- **Limits:** No saved-questions management UI panel added. Permission enforced in API; students cannot create/delete.

## 8. Offline use (package as one program)
- **What:** `build_app.py` (PyInstaller build script) and `run_desktop.py` (desktop entry point that opens browser and stores DB in per-user data folder).
- **Data location:** Windows `%APPDATA%\Sabr`, macOS `~/Library/Application Support/Sabr`, Linux `~/.local/share/Sabr`.
- **Limits / not tested:** PyInstaller build was **not executed** in this environment (PyInstaller not installed). Windows packaging was **not tested** (no Windows machine). macOS packaging was **not tested** as a built .app/binary. The scripts are provided and the app still runs normally via `python app.py`.

## Tests / verification
- `python -m unittest discover tests`: **30 tests OK** (includes 5 new tests for baseline/why/quality/cleaning).
- `python evaluate.py offline`: **42/50 correct (84%)**. Same 8 original misses remain.
- Not run: PyInstaller build, Windows/Mac packaged executable, browser end-to-end automated UI tests for new panels.
