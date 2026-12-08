"""SQLite storage for users and uploaded files."""
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from werkzeug.security import check_password_hash, generate_password_hash

ROLES = ("student", "instructor")


def path():
    return Path(os.environ.get("DSS_DB") or Path(__file__).parent / "instance" / "dss.sqlite")


@contextmanager
def connect():
    path().parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path())
    con.row_factory = sqlite3.Row
    con.executescript("""
      CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
          password TEXT NOT NULL, role TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS uploads(id INTEGER PRIMARY KEY, owner INTEGER NOT NULL, filename TEXT NOT NULL,
          content BLOB NOT NULL, shared INTEGER NOT NULL DEFAULT 0, UNIQUE(owner, filename));
      CREATE TABLE IF NOT EXISTS saved_questions(id INTEGER PRIMARY KEY, owner INTEGER NOT NULL,
          title TEXT NOT NULL, question TEXT NOT NULL, dataset TEXT, chart_type TEXT,
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);""")
    try:
        with con:
            yield con
    finally:
        con.close()


def create_user(username, password, role="student"):
    username = username.strip().lower()
    if not (3 <= len(username) <= 30 and username.replace("_", "").isalnum()):
        raise ValueError("Username must be 3-30 letters, numbers or underscores.")
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters.")
    if role not in ROLES:
        raise ValueError("Unknown role.")
    try:
        with connect() as con:
            return con.execute("INSERT INTO users(username,password,role) VALUES(?,?,?)",
                               (username, generate_password_hash(password), role)).lastrowid
    except sqlite3.IntegrityError:
        raise ValueError("That username is already taken.")


def check_login(username, password):
    with connect() as con:
        row = con.execute("SELECT * FROM users WHERE username=?", (username.strip().lower(),)).fetchone()
    return dict(row) if row and check_password_hash(row["password"], password) else None


def get_user(user_id):
    with connect() as con:
        row = con.execute("SELECT id,username,role FROM users WHERE id=?", (user_id,)).fetchone()
    return dict(row) if row else None


def save_upload(owner, filename, content, shared):
    with connect() as con:
        con.execute("DELETE FROM uploads WHERE owner=? AND filename=?", (owner, filename))
        return con.execute("INSERT INTO uploads(owner,filename,content,shared) VALUES(?,?,?,?)",
                           (owner, filename, content, int(shared))).lastrowid


def visible_uploads(user):
    """Instructors see every file; students see their own and shared ones."""
    sql = ("SELECT u.id,u.owner,u.filename,u.shared,p.username FROM uploads u JOIN users p ON p.id=u.owner "
           "WHERE ?='instructor' OR u.owner=? OR u.shared=1 ORDER BY u.id")
    with connect() as con:
        return [dict(r) for r in con.execute(sql, (user["role"], user["id"]))]


def upload_content(upload_id):
    with connect() as con:
        return con.execute("SELECT content FROM uploads WHERE id=?", (upload_id,)).fetchone()["content"]


def delete_upload(upload_id, user):
    with connect() as con:
        return con.execute("DELETE FROM uploads WHERE id=? AND (owner=? OR ?='instructor')",
                           (upload_id, user["id"], user["role"])).rowcount


def save_question(owner, title, question, dataset=None, chart_type=None):
    title = (title or "").strip()[:120]
    question = (question or "").strip()[:500]
    if not title or not question:
        raise ValueError("Title and question are required.")
    with connect() as con:
        return con.execute("INSERT INTO saved_questions(owner,title,question,dataset,chart_type) VALUES(?,?,?,?,?)",
                           (owner, title, question, dataset or None, chart_type or None)).lastrowid


def list_saved_questions():
    with connect() as con:
        return [dict(r) for r in con.execute(
            "SELECT q.id,q.title,q.question,q.dataset,q.chart_type,q.created_at,u.username AS owner_name "
            "FROM saved_questions q JOIN users u ON u.id=q.owner ORDER BY q.id DESC")]


def delete_saved_question(question_id, user):
    with connect() as con:
        return con.execute("DELETE FROM saved_questions WHERE id=? AND ?='instructor'",
                           (question_id, user["role"])).rowcount
