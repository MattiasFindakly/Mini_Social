import os
import re
import secrets
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Cookie, Depends, FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

BASE = Path(__file__).parent
DB_FILE = os.environ.get("VIMMEL_DB", BASE / "vimmel.db")
COOKIE = "vimmel_session"
SESSION_DAYS = 30
UPLOADS = Path(os.environ.get("VIMMEL_UPLOADS", BASE / "uploads"))
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_POST_LENGTH = 5000

hasher = PasswordHasher()
UPLOADS.mkdir(parents=True, exist_ok=True)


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
            CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                text TEXT NOT NULL,
                image TEXT,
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


# ---------- Bilder ----------

def image_extension(data):
    """Tittar på filens innehåll, eftersom filnamnet kan ljuga."""
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None


def save_image(upload):
    """Sparar en uppladdad bild i uploads/ och returnerar det nya filnamnet."""
    data = upload.file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "Bilden får vara högst 10 MB")
    extension = image_extension(data)
    if extension is None:
        raise HTTPException(400, "Bilden måste vara JPG, PNG, GIF eller WEBP")
    filename = secrets.token_hex(16) + extension
    (UPLOADS / filename).write_bytes(data)
    return filename


# ---------- Inlägg ----------

POSTS_SQL = """
    SELECT posts.id, posts.text, posts.image,
           strftime('%Y-%m-%dT%H:%M:%SZ', posts.created_at) AS created_at,
           users.id AS user_id, users.username, users.name
    FROM posts JOIN users ON users.id = posts.user_id
"""


def post_to_dict(row):
    return {
        "id": row["id"],
        "text": row["text"],
        "image": f"/uploads/{row['image']}" if row["image"] else None,
        "created_at": row["created_at"],
        "user": {"id": row["user_id"], "username": row["username"], "name": row["name"]},
    }


@app.get("/api/posts")
def list_posts(user=Depends(current_user)):
    with db() as conn:
        rows = conn.execute(POSTS_SQL + "ORDER BY posts.id DESC LIMIT 50").fetchall()
    return [post_to_dict(row) for row in rows]


@app.post("/api/posts", status_code=201)
def create_post(
    text: str = Form(""),
    image: UploadFile | None = File(None),
    user=Depends(current_user),
):
    text = text.replace("\r\n", "\n").strip()
    has_image = image is not None and bool(image.filename)
    if not text and not has_image:
        raise HTTPException(400, "Skriv något eller välj en bild")
    if len(text) > MAX_POST_LENGTH:
        raise HTTPException(400, f"Inlägget får vara högst {MAX_POST_LENGTH} tecken")
    filename = save_image(image) if has_image else None
    with db() as conn:
        post_id = conn.execute(
            "INSERT INTO posts (user_id, text, image) VALUES (?, ?, ?)",
            (user["id"], text, filename),
        ).lastrowid
        row = conn.execute(POSTS_SQL + "WHERE posts.id = ?", (post_id,)).fetchone()
    return post_to_dict(row)


# ---------- Webbsidan ----------

@app.middleware("http")
async def no_cache(request, call_next):
    # Annars kan webbläsaren visa gammal CSS/JS medan vi bygger
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache"
    if request.url.path.startswith("/uploads/"):
        response.headers["X-Content-Type-Options"] = "nosniff"
    return response


app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
app.mount("/uploads", StaticFiles(directory=UPLOADS), name="uploads")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(BASE / "static" / "index.html")
