import os
import re
import secrets
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Cookie, Depends, FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

BASE = Path(__file__).parent
DB_FILE = os.environ.get("VIMMEL_DB", BASE / "vimmel.db")
COOKIE = "vimmel_session"
SESSION_DAYS = 30

hasher = PasswordHasher()


# ---------- Databas ----------

@contextmanager
def db():
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:  # sparar om allt gick bra, ångrar annars
            yield conn
    finally:
        conn.close()


def init_db():
    with db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                username TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
        """)


@asynccontextmanager
async def lifespan(app):
    init_db()
    yield


app = FastAPI(title="Vimmel", lifespan=lifespan)


# ---------- Inloggning ----------

class Register(BaseModel):
    name: str
    username: str
    password: str


class Login(BaseModel):
    username: str
    password: str


def public_user(row):
    """Det om en användare som får skickas till webbläsaren."""
    return {"id": row["id"], "username": row["username"], "name": row["name"]}


def start_session(conn, response, user_id):
    token = secrets.token_urlsafe(32)
    conn.execute("INSERT INTO sessions (token, user_id) VALUES (?, ?)", (token, user_id))
    response.set_cookie(COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True, samesite="lax")


def current_user(token: str | None = Cookie(None, alias=COOKIE)):
    """Lägg till user=Depends(current_user) på allt som kräver inloggning."""
    with db() as conn:
        row = conn.execute(
            "SELECT users.* FROM sessions JOIN users ON users.id = sessions.user_id "
            "WHERE token = ? AND sessions.created_at > datetime('now', ?)",
            (token, f"-{SESSION_DAYS} days"),
        ).fetchone()
    if row is None:
        raise HTTPException(401, "Du är inte inloggad")
    return public_user(row)


@app.post("/api/register", status_code=201)
def register(data: Register, response: Response):
    name = data.name.strip()
    username = data.username.strip().lower()
    if not 1 <= len(name) <= 40:
        raise HTTPException(400, "Namnet måste vara 1–40 tecken")
    if not re.fullmatch(r"[a-z0-9_.]{3,20}", username):
        raise HTTPException(400, "Användarnamnet måste vara 3–20 tecken: a–z, 0–9, punkt eller understreck")
    if not 6 <= len(data.password) <= 200:
        raise HTTPException(400, "Lösenordet måste vara 6–200 tecken")

    password_hash = hasher.hash(data.password)
    try:
        with db() as conn:
            user_id = conn.execute(
                "INSERT INTO users (username, name, password_hash) VALUES (?, ?, ?)",
                (username, name, password_hash),
            ).lastrowid
            start_session(conn, response, user_id)
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Användarnamnet är upptaget")
    return {"id": user_id, "username": username, "name": name}


@app.post("/api/login")
def login(data: Login, response: Response):
    wrong = HTTPException(401, "Fel användarnamn eller lösenord")
    with db() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username = ?", (data.username.strip().lower(),)
        ).fetchone()
        if row is None:
            raise wrong
        try:
            hasher.verify(row["password_hash"], data.password)
        except VerifyMismatchError:
            raise wrong
        start_session(conn, response, row["id"])
    return public_user(row)


@app.post("/api/logout")
def logout(response: Response, token: str | None = Cookie(None, alias=COOKIE)):
    with db() as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
    response.delete_cookie(COOKIE)
    return {"ok": True}


@app.get("/api/me")
def me(user=Depends(current_user)):
    return user


# ---------- Webbsidan ----------

@app.middleware("http")
async def no_cache(request, call_next):
    # Annars kan webbläsaren visa gammal CSS/JS medan vi bygger
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache"
    return response


app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(BASE / "static" / "index.html")
