"""Web server.  Run:  python app.py   then open http://127.0.0.1:5000"""
import json
import os
import secrets
from functools import wraps
from pathlib import Path

from flask import Flask, g, jsonify, request, send_from_directory, session

import agent
import db
import llm
import loader
from tools import ToolError

BASE = Path(__file__).parent
llm.load_env()


def secret_key():
    file = db.path().parent / "secret_key"
    file.parent.mkdir(parents=True, exist_ok=True)
    if not file.exists():
        file.write_text(secrets.token_hex(32))
    return file.read_text()


app = Flask(__name__, static_folder=None)
app.config.update(MAX_CONTENT_LENGTH=100 * 1024 * 1024, SECRET_KEY=secret_key(),
                  SESSION_COOKIE_SAMESITE="Strict", SESSION_COOKIE_HTTPONLY=True)
SAMPLES, CACHE, HISTORY = {}, {}, {}


def load_samples():
    SAMPLES.clear()
    for file in sorted((BASE / "data").glob("*.csv")):
        SAMPLES.update(loader.load(file.name, file.read_bytes()))


def datasets_for(user):
    """Built-in datasets plus the uploads this user may see: (data, listing)."""
    sources = json.loads((BASE / "data" / "sources.json").read_text(encoding="utf-8"))
    data = dict(SAMPLES)
    info = {n: {"source": sources.get(n, ""), "upload_id": None} for n in SAMPLES}
    for item in db.visible_uploads(user):
        key = (str(db.path()), item["id"], item["owner"], item["filename"])
        if key not in CACHE:
            CACHE[key] = loader.load(item["filename"], db.upload_content(item["id"]))
        for name, value in CACHE[key].items():
            if item["owner"] != user["id"]:
                name = f"{name} ({item['username']})"
            elif name in SAMPLES:
                name = f"{name} (mine)"
            data[name] = value
            info[name] = {"source": f"Uploaded by {item['username']}" + (", shared" if item["shared"] else ""),
                          "upload_id": item["id"],
                          "can_delete": item["owner"] == user["id"] or user["role"] == "instructor"}
    listing = [{"name": n, "rows": len(df), "columns": [str(c) for c in df.columns], "notes": notes, **info[n]}
               for n, (df, notes) in data.items()]
    return data, listing


def signed_in(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        g.user = db.get_user(session.get("user_id"))
        if not g.user:
            return jsonify(error="Please sign in."), 401
        return view(*args, **kwargs)
    return wrapped


@app.get("/")
def home():
    return send_from_directory(BASE / "static", "index.html")


@app.get("/fonts/<path:name>")
def font(name):
    return send_from_directory(BASE / "static" / "fonts", name)


@app.get("/api/me")
@signed_in
def me():
    return jsonify(user=g.user, ai=llm.provider(), datasets=datasets_for(g.user)[1])


def start_session(user_id):
    session.clear()
    session["user_id"] = user_id


@app.post("/api/register")
def register():
    body = request.get_json(silent=True) or {}
    try:    # self-registration always creates a student
        start_session(db.create_user(str(body.get("username", "")), str(body.get("password", ""))))
    except ValueError as error:
        return jsonify(error=str(error)), 400
    return jsonify(ok=True)


@app.post("/api/login")
def login():
    body = request.get_json(silent=True) or {}
    user = db.check_login(str(body.get("username", "")), str(body.get("password", "")))
    if not user:
        return jsonify(error="Wrong username or password."), 401
    start_session(user["id"])
    return jsonify(ok=True)


@app.post("/api/logout")
def logout():
    HISTORY.pop(session.get("user_id"), None)
    session.clear()
    return jsonify(ok=True)


@app.post("/api/upload")
@signed_in
def upload():
    file = request.files.get("file")
    if not file or not file.filename:
        return jsonify(error="Choose a file first."), 400
    name, content = Path(file.filename).name, file.read()
    try:
        loaded = loader.load(name, content)
        raw_frames = loader._read_raw(name, content)
        quality = {k: loader.quality_report(v) for k, v in raw_frames.items()}
    except Exception as error:
        return jsonify(error=f"Could not read the file: {error}"), 400
    shared = g.user["role"] == "instructor" and request.form.get("shared") == "1"
    upload_id = db.save_upload(g.user["id"], name, content, shared)
    added = [f"{n} (mine)" if n in SAMPLES else n for n in loaded]
    return jsonify(added=added, datasets=datasets_for(g.user)[1], quality=quality, upload_id=upload_id, filename=name)


@app.delete("/api/upload/<int:upload_id>")
@signed_in
def remove(upload_id):
    if not db.delete_upload(upload_id, g.user):
        return jsonify(error="You cannot delete that file."), 403
    HISTORY.pop(g.user["id"], None)
    return jsonify(datasets=datasets_for(g.user)[1])


@app.get("/api/saved")
@signed_in
def saved_list():
    return jsonify(questions=db.list_saved_questions())


@app.post("/api/saved")
@signed_in
def saved_create():
    if g.user["role"] != "instructor":
        return jsonify(error="Only instructors can save questions."), 403
    body = request.get_json(silent=True) or {}
    try:
        qid = db.save_question(g.user["id"], body.get("title",""), body.get("question",""),
                               body.get("dataset"), body.get("chart_type"))
    except ValueError as e:
        return jsonify(error=str(e)), 400
    return jsonify(id=qid, questions=db.list_saved_questions())


@app.delete("/api/saved/<int:qid>")
@signed_in
def saved_delete(qid):
    if not db.delete_saved_question(qid, g.user):
        return jsonify(error="Only instructors can delete saved questions."), 403
    return jsonify(questions=db.list_saved_questions())


@app.post("/api/compare")
@signed_in
def compare():
    body = request.get_json(silent=True) or {}
    a, b = body.get("dataset_a"), body.get("dataset_b")
    key = body.get("key")
    cols = body.get("columns") or None
    data, _ = datasets_for(g.user)
    if not a or not b or a not in data or b not in data:
        return jsonify(error="Choose two datasets you can access."), 400
    if not key:
        return jsonify(error="Choose a key column to match items."), 400
    try:
        result = tools.compare_datasets(data[a][0], data[b][0], key, cols, name_a=a, name_b=b)
    except ToolError as error:
        return jsonify(error=str(error)), 422
    result["dataset"] = f"{a} vs {b}"
    result["tool"] = "compare"
    result["trace"] = [f"Compared datasets '{a}' and '{b}' on key '{key}'."]
    result["notes"] = result.get("notes", [])
    return jsonify({"results":[result], "planner":"compare tool", "warning":None})


@app.post("/api/clean")
@signed_in
def clean_upload():
    body = request.get_json(silent=True) or {}
    upload_id = body.get("upload_id")
    options = body.get("options") or {}
    if not upload_id:
        return jsonify(error="Missing upload_id."), 400
    # permission check
    uploads = db.visible_uploads(g.user)
    item = next((u for u in uploads if u["id"] == int(upload_id)), None)
    if not item or (item["owner"] != g.user["id"] and g.user["role"] != "instructor"):
        return jsonify(error="You cannot clean that file."), 403
    try:
        content = db.upload_content(int(upload_id))
        raw_frames = loader._read_raw(item["filename"], content)
    except Exception as error:
        return jsonify(error=f"Could not read the file: {error}"), 400
    cleaned = {}
    logs = {}
    for key, frame in raw_frames.items():
        out, log = loader.apply_cleaning(frame, options)
        if out.empty:
            return jsonify(error=f"Cleaning would remove all rows from '{key}'."), 400
        cleaned[key] = out
        logs[key] = log
    # save as new CSV (single) or Excel? simplest: CSV per dataset, name <name> (cleaned)
    import io as _io
    for key, out in cleaned.items():
        buf = _io.BytesIO()
        out.to_csv(buf, index=False)
        new_name = f"{Path(item['filename']).stem} (cleaned).csv" if len(cleaned) == 1 else f"{key} (cleaned).csv"
        db.save_upload(g.user["id"], new_name, buf.getvalue(), False)
    HISTORY.pop(g.user["id"], None)
    return jsonify(datasets=datasets_for(g.user)[1], log=logs)


@app.post("/api/ask")
@signed_in
def ask():
    body = request.get_json(silent=True) or {}
    question = str(body.get("question", "")).strip()
    if not question:
        return jsonify(error="Type a question first."), 400
    try:
        reply = agent.answer(question[:500], datasets_for(g.user)[0], body.get("dataset") or None,
                             body.get("metric") or None, HISTORY.get(g.user["id"]),
                             baseline=body.get("baseline") or None,
                             chart_type=body.get("chart_type") or None)
    except ToolError as error:
        return jsonify(error=str(error), options=error.options), 422
    HISTORY[g.user["id"]] = reply.pop("plan")
    return jsonify(reply)


@app.post("/api/reset")
@signed_in
def reset():
    HISTORY.pop(g.user["id"], None)
    return jsonify(ok=True)


@app.errorhandler(413)
def too_large(_):
    return jsonify(error="File is larger than 100 MB."), 413


load_samples()

if __name__ == "__main__":
    # 0.0.0.0 so the app also works inside containers and on Render.
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
