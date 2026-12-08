# Computer Engineering Data Analysis and Decision Support System

## Run it (Python 3.10 or newer)
* Windows: double-click `run_windows.bat`. The first run installs packages and needs internet.
  If the page does not load, wait a few seconds and refresh.
* macOS / Linux: `pip install -r requirements.txt`, `python app.py`, open http://127.0.0.1:5000

Create a student account on the sign-in page. For an instructor account, run `add_instructor.bat`
after the first run (or `python manage.py instructor NAME`).
Instructors can share files with students, and see and delete every upload.

## Free AI planner (optional)
1. Sign up at https://console.groq.com (free plan) and create an API key.
2. Double-click `setup_key.bat`, paste the key after `GROQ_API_KEY=`, save.
3. Restart the app. The header should say "AI planner: groq".

Other choices: a Google Gemini key (`GEMINI_API_KEY`, check its current free limits), or a local model
with no key: install Ollama, run `ollama pull qwen2.5:3b`, and set `LLM_PROVIDER=ollama` in `.env`.
Free plans limit how many requests you can make; if a limit or error occurs, the app uses the offline rules and says so.
Model names change over time: set `LLM_MODEL` in `.env` if one stops working.
Column names and a few example values (and, for Arabic, the explanation text) are sent to the service.
Do not upload private data while an online provider is on. Never share your `.env` file.

## Measure accuracy
    python evaluate.py offline
    python evaluate.py ai        (takes about 6 minutes on a free plan)
40 questions in `eval/questions.json`; details in `eval/results_*.csv`. Offline score when delivered: 32/40.

## Data
`data/sources.json` says which datasets are REAL and which are SYNTHETIC.
Real: microcontrollers and embedded systems (MLPerf Tiny v1.2), temperature (Numenta NAB).
Synthetic: IoT power, sensor failures, lab equipment.

### Adding Kaggle or Hugging Face data
Download the CSV (Kaggle needs a free account) and upload it on the page. Example with real IoT sensor readings:
https://www.kaggle.com/datasets/garystafford/environmental-sensor-data-132k
(not tested with this app; it holds environment readings, not power consumption). Check each dataset's
license, cite it, and check on its page whether it is real or simulated.

## Ask
English or Arabic. Follow up with "now show only Lab 2" or "top 3". Chain up to 3 steps with "then"/"and compare".
"Save report as PDF" opens the print window: choose "Save as PDF".

## Tests
    python -m unittest discover tests

## New features
- **Baseline comparison:** aggregate/performance results compare items to a median (or selected) reference within the same dataset, with source label.
- **Explain why:** cautious “may be related to” note using only other numeric columns in the same dataset.
- **Data quality report:** upload report (missing, duplicates, constants, mixed units, impossible readings) and “Create cleaned copy” (original never changed).
- **Chart selector:** bar/line/scatter/histogram/box (whitelisted; validated for data fit).
- **Compare two files:** `/api/compare` compares two accessible datasets by key column with difference/percent change.
- **What-if battery life:** estimate = capacity_mAh × usable_fraction / average_current_mA (or power/voltage conversion); shows formula/assumptions.
- **Saved questions:** instructors can save/list/delete questions via API; students can list and run them via normal ask flow.

## Desktop packaging (PyInstaller)
Build on the target OS (not cross-platform):
- Windows: `python -m pip install pyinstaller` then `python build_app.py`
- macOS: `python3 -m pip install pyinstaller` then `python3 build_app.py`

Run `dist/Sabr/Sabr` (or `Sabr.exe`). The app opens a browser automatically.
User data (SQLite DB/uploads) is stored in a per-user folder, not inside the program folder:
- Windows: `%APPDATA%\Sabr`
- macOS: `~/Library/Application Support/Sabr`
- Linux: `~/.local/share/Sabr`

Packaging was not executed/tested in this environment; build on each OS and verify.

## Limits
For use on your own computer (no HTTPS or login-attempt limit). The offline planner depends on keywords.
Follow-up memory is lost on restart. Anomaly detection is a simple statistical rule, not a trained model.
Battery-life is an estimate (ignores sleep modes, battery aging, temperature, discharge curve).
Data-quality “impossible value” rules are name-based heuristics.
