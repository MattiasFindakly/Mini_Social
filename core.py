"""Det som alla delar av Vimmel behöver: databasen, bilder, den inloggade användaren och vänskaper."""
import os
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from fastapi import Cookie, HTTPException

BASE = Path(__file__).parent
DB_FILE = os.environ.get("VIMMEL_DB", BASE / "vimmel.db")
COOKIE = "vimmel_session"
SESSION_DAYS = 30
UPLOADS = Path(os.environ.get("VIMMEL_UPLOADS", BASE / "uploads"))
MAX_IMAGE_BYTES = 10 * 1024 * 1024
REACTIONS = ["❤️", "😂", "😮", "😢", "🔥"]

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


def add_column(conn, table, column, definition):
    """Lägger till en kolumn i databaser som skapades innan den fanns."""
    if column not in [row["name"] for row in conn.execute(f"PRAGMA table_info({table})")]:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


# ---------- Hjälpfunktioner ----------

def clean_name(name):
    name = name.strip()
    if not 1 <= len(name) <= 40:
        raise HTTPException(400, "Namnet måste vara 1–40 tecken")
    return name


def clean_text(text, max_length, what):
    text = text.replace("\r\n", "\n").strip()
    if len(text) > max_length:
        raise HTTPException(400, f"{what} får vara högst {max_length} tecken")
    return text


def require_row(conn, table, row_id, message):
    row = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (row_id,)).fetchone()
    if row is None:
        raise HTTPException(404, message)
    return row


def require_own(conn, table, row_id, user_id, missing):
    row = require_row(conn, table, row_id, missing)
    if row["user_id"] != user_id:
        raise HTTPException(403, "Du kan bara ändra och ta bort dina egna")
    return row


def image_url(filename):
    return f"/uploads/{filename}" if filename else None


def public_user(row):
    """Det om en användare som får skickas till webbläsaren."""
    return {"id": row["id"], "username": row["username"], "name": row["name"],
            "avatar": image_url(row["avatar"])}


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


def has_file(upload):
    return upload is not None and bool(upload.filename)


def read_image(upload):
    """Läser och kontrollerar en uppladdad bild. Returnerar (innehåll, filändelse)."""
    data = upload.file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "Bilden får vara högst 10 MB")
    extension = image_extension(data)
    if extension is None:
        raise HTTPException(400, "Bilden måste vara JPG, PNG, GIF eller WEBP")
    return data, extension


def write_image(image):
    """Sparar i uploads/ och returnerar det nya filnamnet."""
    data, extension = image
    filename = secrets.token_hex(16) + extension
    (UPLOADS / filename).write_bytes(data)
    return filename


def delete_image(filename):
    if filename:
        (UPLOADS / filename).unlink(missing_ok=True)


def read_content(text, image, max_length, what):
    """Gemensamt för inlägg och händelser: det krävs text eller bild."""
    text = clean_text(text, max_length, what)
    if not text and not has_file(image):
        raise HTTPException(400, "Skriv något eller välj en bild")
    filename = write_image(read_image(image)) if has_file(image) else None
    return text, filename


def delete_images(rows):
    for row in rows:
        delete_image(row["image"])


def edit_content(conn, table, row, text, image, remove_image, max_length, what):
    """Ändrar text och bild. Returnerar den gamla bilden om den ska raderas."""
    text = clean_text(text, max_length, what)
    new_image = read_image(image) if has_file(image) else None
    kept = None if remove_image else row["image"]
    if not text and not new_image and not kept:
        raise HTTPException(400, "Skriv något eller välj en bild")
    filename = write_image(new_image) if new_image else kept
    if (text, filename) != (row["text"], row["image"]):
        conn.execute(
            f"UPDATE {table} SET text = ?, image = ?, edited_at = CURRENT_TIMESTAMP WHERE id = ?",
            (text, filename, row["id"]),
        )
    return row["image"] if filename != row["image"] else None


# ---------- Vem som får se ett inlägg ----------

MY_GROUPS = "(SELECT group_id FROM group_members WHERE user_id = ? AND accepted)"


def is_member(conn, group_id, user_id):
    return conn.execute("SELECT 1 FROM group_members WHERE group_id = ? AND user_id = ? AND accepted",
                        (group_id, user_id)).fetchone() is not None


def require_post(conn, post_id, user_id):
    """Inlägget, om du får se det."""
    post = conn.execute("SELECT posts.*, user_groups.private FROM posts "
                        "LEFT JOIN user_groups ON user_groups.id = posts.group_id WHERE posts.id = ?", (post_id,)).fetchone()
    if post is None or (post["private"] and not is_member(conn, post["group_id"], user_id)):
        raise HTTPException(404, "Inlägget finns inte längre")
    return post


# ---------- Inloggad användare och vänner ----------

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


def user_by_name(conn, username):
    row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    if row is None:
        raise HTTPException(404, "Användaren finns inte")
    return row


def friendship(conn, a, b):
    """Raden mellan två personer, oavsett vem som skickade förfrågan."""
    return conn.execute(
        "SELECT * FROM friendships WHERE (from_id = ? AND to_id = ?) OR (from_id = ? AND to_id = ?)",
        (a, b, b, a),
    ).fetchone()


def friend_status(conn, viewer_id, other_id):
    """me, none, sent (du har frågat), received (de har frågat) eller friends."""
    if viewer_id == other_id:
        return "me"
    row = friendship(conn, viewer_id, other_id)
    if row is None:
        return "none"
    if row["accepted"]:
        return "friends"
    return "sent" if row["from_id"] == viewer_id else "received"


def friends_of(conn, user_id):
    return conn.execute(
        "SELECT users.* FROM friendships JOIN users "
        "ON users.id = CASE WHEN from_id = :id THEN to_id ELSE from_id END "
        "WHERE accepted AND :id IN (from_id, to_id) ORDER BY users.name",
        {"id": user_id},
    ).fetchall()
