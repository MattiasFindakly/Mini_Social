import heapq
import os
import re
import secrets
import sqlite3
import threading
import time
from bisect import insort
from collections import Counter, defaultdict
from contextlib import asynccontextmanager, contextmanager
from itertools import islice
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Cookie, Depends, FastAPI, File, Form, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import botlife
import bots

BASE = Path(__file__).parent
DB_FILE = os.environ.get("VIMMEL_DB", BASE / "vimmel.db")
COOKIE = "vimmel_session"
SESSION_DAYS = 30
UPLOADS = Path(os.environ.get("VIMMEL_UPLOADS", BASE / "uploads"))
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_POST_LENGTH = 5000
MAX_STORY_LENGTH = 200
MAX_BIO_LENGTH = 300
MAX_MOOD_LENGTH = 60
MAX_COMMENT_LENGTH = 1000
REACTIONS = ["❤️", "😂", "😮", "😢", "🔥"]
EXTEND_CHOICES = ["none", "friends", "all"]  # vem får bygga vidare
LIKE_EMOJI = "❤️"  # den reaktion som räknas som "gillad"
PAGE_SIZE = 20     # inlägg per sida
SUGGESTIONS = 5    # vänförslag som visas
INTERESTS = ["Mat", "Fika", "Gaming", "Träning", "Musik", "Film", "Djur",
             "Resor", "Mode", "Böcker", "Foto", "Natur", "Teknik", "Politik"]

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


# Databasen skriver själv en avisering när något händer, så att det blir rätt
# oavsett om det är en människa eller en bot som gör det. Bottar får inga egna.
NOTIFICATIONS_SQL = """
    CREATE TABLE IF NOT EXISTS notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        actor_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        kind TEXT NOT NULL,  -- reaction, comment, reply, addition eller friend
        post_id INTEGER REFERENCES posts(id) ON DELETE CASCADE,
        comment_id INTEGER REFERENCES comments(id) ON DELETE CASCADE,
        addition_id INTEGER REFERENCES additions(id) ON DELETE CASCADE,
        seen INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX IF NOT EXISTS notifications_user ON notifications(user_id, id);
    CREATE INDEX IF NOT EXISTS notifications_post ON notifications(post_id);
    CREATE INDEX IF NOT EXISTS notifications_comment ON notifications(comment_id);

    CREATE TRIGGER IF NOT EXISTS notify_post_reaction AFTER INSERT ON post_reactions BEGIN
        INSERT INTO notifications (user_id, actor_id, kind, post_id)
        SELECT users.id, NEW.user_id, 'reaction', NEW.post_id
        FROM posts JOIN users ON users.id = posts.user_id
        WHERE posts.id = NEW.post_id AND NOT users.is_bot AND users.id != NEW.user_id;
    END;
    CREATE TRIGGER IF NOT EXISTS unnotify_post_reaction AFTER DELETE ON post_reactions BEGIN
        DELETE FROM notifications WHERE kind = 'reaction' AND post_id = OLD.post_id
            AND comment_id IS NULL AND actor_id = OLD.user_id;
    END;
    CREATE TRIGGER IF NOT EXISTS notify_comment_reaction AFTER INSERT ON comment_reactions BEGIN
        INSERT INTO notifications (user_id, actor_id, kind, post_id, comment_id)
        SELECT users.id, NEW.user_id, 'reaction', comments.post_id, comments.id
        FROM comments JOIN users ON users.id = comments.user_id
        WHERE comments.id = NEW.comment_id AND NOT users.is_bot AND users.id != NEW.user_id;
    END;
    CREATE TRIGGER IF NOT EXISTS unnotify_comment_reaction AFTER DELETE ON comment_reactions BEGIN
        DELETE FROM notifications WHERE kind = 'reaction' AND comment_id = OLD.comment_id
            AND actor_id = OLD.user_id;
    END;
    -- En kommentar går till den som äger inlägget, den som äger tråden och den som nämns först med @namn
    CREATE TRIGGER IF NOT EXISTS notify_comment AFTER INSERT ON comments BEGIN
        INSERT INTO notifications (user_id, actor_id, kind, post_id, comment_id)
        SELECT id, NEW.user_id, CASE WHEN to_them THEN 'reply' ELSE 'comment' END, NEW.post_id, NEW.id
        FROM (SELECT id, is_bot,
                     id = (SELECT user_id FROM posts WHERE id = NEW.post_id) AS owner,
                     id IS (SELECT user_id FROM comments WHERE id = NEW.parent_id)
                     OR '@' || username = substr(NEW.text, 1, instr(NEW.text || ' ', ' ') - 1) AS to_them
              FROM users)
        WHERE (owner OR to_them) AND NOT is_bot AND id != NEW.user_id;
    END;
    CREATE TRIGGER IF NOT EXISTS notify_addition AFTER INSERT ON additions BEGIN
        INSERT INTO notifications (user_id, actor_id, kind, post_id, addition_id)
        SELECT users.id, NEW.user_id, 'addition', NEW.post_id, NEW.id
        FROM posts JOIN users ON users.id = posts.user_id
        WHERE posts.id = NEW.post_id AND NOT users.is_bot AND users.id != NEW.user_id;
    END;
    CREATE TRIGGER IF NOT EXISTS notify_friend AFTER UPDATE OF accepted ON friendships
    WHEN NEW.accepted AND NOT OLD.accepted BEGIN
        INSERT INTO notifications (user_id, actor_id, kind)
        SELECT id, NEW.to_id, 'friend' FROM users WHERE id = NEW.from_id AND NOT is_bot;
    END;
"""


def add_column(conn, table, column, definition):
    """Lägger till en kolumn i databaser som skapades innan den fanns."""
    if column not in [row["name"] for row in conn.execute(f"PRAGMA table_info({table})")]:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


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
            CREATE TABLE IF NOT EXISTS stories (
                id INTEGER PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                text TEXT NOT NULL,
                image TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS story_views (
                story_id INTEGER NOT NULL REFERENCES stories(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                PRIMARY KEY (story_id, user_id)
            );
            CREATE TABLE IF NOT EXISTS comments (
                id INTEGER PRIMARY KEY,
                post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
                parent_id INTEGER REFERENCES comments(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                text TEXT NOT NULL,
                image TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS comments_post ON comments(post_id);
            CREATE TABLE IF NOT EXISTS post_reactions (
                post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                emoji TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (post_id, user_id)
            );
            CREATE TABLE IF NOT EXISTS comment_reactions (
                comment_id INTEGER NOT NULL REFERENCES comments(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                emoji TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (comment_id, user_id)
            );
            CREATE TABLE IF NOT EXISTS additions (
                id INTEGER PRIMARY KEY,
                post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                text TEXT NOT NULL,
                image TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                edited_at TEXT
            );
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            -- Det bottarna ska göra om en stund (se botlife.py)
            CREATE TABLE IF NOT EXISTS bot_plans (
                id INTEGER PRIMARY KEY,
                wait REAL NOT NULL,
                kind TEXT NOT NULL,
                data TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS friendships (
                from_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                to_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                accepted INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (from_id, to_id)
            );
            -- Högst en rad per par, oavsett vem som frågade
            CREATE UNIQUE INDEX IF NOT EXISTS friendships_pair
                ON friendships (min(from_id, to_id), max(from_id, to_id));
        """)
        add_column(conn, "posts", "extend", "TEXT NOT NULL DEFAULT 'none'")
        add_column(conn, "posts", "edited_at", "TEXT")
        add_column(conn, "comments", "edited_at", "TEXT")
        add_column(conn, "users", "avatar", "TEXT")
        add_column(conn, "users", "cover", "TEXT")
        add_column(conn, "users", "bio", "TEXT NOT NULL DEFAULT ''")
        add_column(conn, "users", "mood", "TEXT NOT NULL DEFAULT ''")
        add_column(conn, "users", "interests", "TEXT NOT NULL DEFAULT ''")
        add_column(conn, "users", "show_likes", "INTEGER NOT NULL DEFAULT 0")
        add_column(conn, "users", "is_bot", "INTEGER NOT NULL DEFAULT 0")
        conn.execute("CREATE INDEX IF NOT EXISTS posts_time ON posts(created_at, id)")
        conn.executescript(NOTIFICATIONS_SQL)


# ---------- Flöde och vänförslag i minnet ----------

class Memory:
    """Vänskaper, inlägg och intressen, hållet i minnet.

    Läses från databasen när servern startar och uppdateras efter varje ändring.
    """

    def __init__(self):
        self.lock = threading.Lock()     # flera anrop kan pågå samtidigt
        self.friends = defaultdict(set)  # person -> vänner
        self.posts = defaultdict(list)   # person -> egna inlägg som (tid, id), äldst först
        self.interests = {}              # person -> intressen
        self.members = defaultdict(set)  # intresse -> personer

    def load(self):
        with db() as conn, self.lock:
            self.friends.clear()
            self.posts.clear()
            self.interests.clear()
            self.members.clear()
            for row in conn.execute("SELECT id, interests FROM users"):
                self._set_interests(row["id"], row["interests"])
            for row in conn.execute("SELECT from_id, to_id FROM friendships WHERE accepted"):
                self.friends[row["from_id"]].add(row["to_id"])
                self.friends[row["to_id"]].add(row["from_id"])
            for row in conn.execute("SELECT id, user_id, created_at FROM posts ORDER BY created_at, id"):
                self.posts[row["user_id"]].append((row["created_at"], row["id"]))

    def add_post(self, user_id, post_id):
        with self.lock, db() as conn:
            row = conn.execute("SELECT created_at FROM posts WHERE id = ?", (post_id,)).fetchone()
            if row:
                insort(self.posts[user_id], (row["created_at"], post_id))

    def remove_post(self, user_id, post_id):
        with self.lock:
            self.posts[user_id] = [post for post in self.posts[user_id] if post[1] != post_id]

    def sync_friends(self, a, b):
        """Läser av databasen, så att minnet blir rätt även om två ändringar sker samtidigt."""
        with self.lock, db() as conn:
            change = set.add if friend_status(conn, a, b) == "friends" else set.discard
            change(self.friends[a], b)
            change(self.friends[b], a)

    def _set_interests(self, user_id, text):  # anroparen håller låset
        for interest in self.interests.pop(user_id, ()):
            self.members[interest].discard(user_id)
        self.interests[user_id] = set(filter(None, text.split(",")))
        for interest in self.interests[user_id]:
            self.members[interest].add(user_id)

    def sync_interests(self, user_id):
        with self.lock, db() as conn:
            row = conn.execute("SELECT interests FROM users WHERE id = ?", (user_id,)).fetchone()
            self._set_interests(user_id, row["interests"])

    def suggestions(self, user_id, skip, limit):
        """[(person, antal gemensamma vänner, gemensamma intressen)], bäst först.

        Flest gemensamma vänner väger tyngst, sedan flest gemensamma intressen.
        """
        with self.lock:
            mutual = Counter(other for friend in self.friends.get(user_id, ())
                             for other in self.friends.get(friend, ()))
            mine = self.interests.get(user_id, set())
            shared = Counter(other for interest in mine for other in self.members[interest])
            candidates = (mutual.keys() | shared.keys()) - skip
            best = heapq.nlargest(limit, candidates, key=lambda p: (mutual[p], shared[p], p))
            return [(p, mutual[p], [i for i in INTERESTS if i in mine and i in self.interests.get(p, ())])
                    for p in best]

    def circle(self, user_id):
        """Du själv och dina vänner."""
        with self.lock:
            return {user_id, *self.friends.get(user_id, ())}

    def feed(self, user_id, before, limit):
        """Id för de nyaste inläggen från dig och dina vänner. before = (tid, id)."""
        people = self.circle(user_id)
        with self.lock:
            # Varje persons lista är redan sorterad, så de behöver bara flätas ihop
            newest_first = heapq.merge(*(reversed(self.posts.get(p, [])) for p in people), reverse=True)
            if before:
                newest_first = (post for post in newest_first if post < before)
            return [post_id for _, post_id in islice(newest_first, limit)]


memory = Memory()


@asynccontextmanager
async def lifespan(app):
    init_db()
    with db() as conn:
        bots.create(conn, UPLOADS, hasher)
    memory.load()
    yield


app = FastAPI(title="Vimmel", lifespan=lifespan)


# ---------- Bottarnas tempo ----------

TEMPOS = {"paus": 0, "lugnt": 120, "lagom": 40, "livligt": 12}  # sekunder mellan nya inlägg
LIVE_SCALE = float(os.environ.get("VIMMEL_LIVE", "1"))  # för tester: 0 = inget nytt, 0.1 = tio gånger fortare
tick_lock = threading.Lock()
last_bot_post = 0.0
last_bot_tick = None


def get_tempo(conn):
    row = conn.execute("SELECT value FROM settings WHERE key = 'tempo'").fetchone()
    return row["value"] if row else "lagom"


def run_bot_plans():
    """Gör det bottarna har planerat och som är dags: reaktioner, svar, vänskaper."""
    global last_bot_tick
    with tick_lock:
        now = time.monotonic()
        passed = now - (last_bot_tick or now)
        last_bot_tick = now
        with db() as conn:
            seconds = TEMPOS[get_tempo(conn)] * LIVE_SCALE
            # På lagom går bottarnas klocka som vanligt, på livligt fortare, på paus står den still
            pairs = botlife.run_plans(conn, passed * TEMPOS["lagom"] / seconds) if seconds else []
        for pair in pairs:
            memory.sync_friends(*pair)


def bot_tick(viewer):
    """Sidan frågar efter nytt var femte sekund, och då får bottarna en chans att göra något.
    Har ingen Vimmel öppet händer alltså ingenting."""
    global last_bot_post
    run_bot_plans()
    with tick_lock:
        with db() as conn:
            seconds = TEMPOS[get_tempo(conn)] * LIVE_SCALE
            if not seconds or time.monotonic() - last_bot_post < seconds:
                return
            new = botlife.new_post(conn, memory.circle(viewer["id"]), viewer)
        if new:
            last_bot_post = time.monotonic()
            memory.add_post(*new)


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


def check_extend(extend):
    if extend not in EXTEND_CHOICES:
        raise HTTPException(400, "Okänt val för vem som får bygga vidare")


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


# ---------- Inloggning ----------

class Register(BaseModel):
    name: str
    username: str
    password: str


class Login(BaseModel):
    username: str
    password: str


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
    name = clean_name(data.name)
    username = data.username.strip().lower()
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
            bots.welcome(conn, user_id)
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Användarnamnet är upptaget")
    return {"id": user_id, "username": username, "name": name, "avatar": None}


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


# ---------- Vänner ----------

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


def may_extend(owner_id, extend, user_id, friend_ids):
    """Får user_id bygga vidare på ett inlägg som ägs av owner_id?"""
    return (user_id == owner_id or extend == "all"
            or (extend == "friends" and owner_id in friend_ids))


@app.post("/api/friends/{username}")
def add_friend(username: str, user=Depends(current_user)):
    """Skickar en förfrågan, eller accepterar om den andra redan har frågat."""
    with db() as conn:
        other = user_by_name(conn, username)
        if other["id"] == user["id"]:
            raise HTTPException(400, "Du kan inte bli vän med dig själv")
        # Ignoreras om det redan finns en rad för paret (skriver först = inga krockar)
        asked = conn.execute("INSERT OR IGNORE INTO friendships (from_id, to_id) VALUES (?, ?)",
                             (user["id"], other["id"])).rowcount
        # Hade den andra redan frågat så är det här ett ja
        conn.execute("UPDATE friendships SET accepted = 1 WHERE from_id = ? AND to_id = ?",
                     (other["id"], user["id"]))
        status = friend_status(conn, user["id"], other["id"])
        if other["is_bot"] and asked and status == "sent":
            botlife.on_request(conn, other["id"], user["id"])
    memory.sync_friends(user["id"], other["id"])
    return {"friend_status": status}


@app.delete("/api/friends/{username}")
def remove_friend(username: str, user=Depends(current_user)):
    """Tar bort en vän, nekar en förfrågan eller ångrar din egen."""
    with db() as conn:
        other = user_by_name(conn, username)
        if other["is_bot"] and friend_status(conn, user["id"], other["id"]) == "friends":
            botlife.on_removed(conn, other["id"], user["id"])
        conn.execute(
            "DELETE FROM friendships WHERE (from_id = ? AND to_id = ?) OR (from_id = ? AND to_id = ?)",
            (user["id"], other["id"], other["id"], user["id"]),
        )
    memory.sync_friends(user["id"], other["id"])
    return {"friend_status": "none"}


@app.get("/api/friend-requests")
def friend_requests(user=Depends(current_user)):
    with db() as conn:
        rows = conn.execute(
            "SELECT users.* FROM friendships JOIN users ON users.id = friendships.from_id "
            "WHERE friendships.to_id = ? AND NOT accepted ORDER BY friendships.created_at DESC",
            (user["id"],),
        ).fetchall()
    return [public_user(row) for row in rows]


@app.get("/api/suggestions")
def suggestions(user=Depends(current_user)):
    """Personer du kanske vill bli vän med."""
    with db() as conn:
        # Inga förslag på dig själv, vänner eller någon med en obesvarad förfrågan
        skip = {user["id"]}
        for row in conn.execute("SELECT from_id, to_id FROM friendships WHERE ? IN (from_id, to_id)",
                                (user["id"],)):
            skip.update((row["from_id"], row["to_id"]))
        found = memory.suggestions(user["id"], skip, SUGGESTIONS)
        if len(found) < SUGGESTIONS:
            # Fyll på med de nyaste, så att rutan inte står tom
            used = [*skip, *(person_id for person_id, _, _ in found)]
            marks = ",".join("?" * len(used))
            newest = conn.execute(
                f"SELECT id FROM users WHERE id NOT IN ({marks}) ORDER BY id DESC LIMIT ?",
                (*used, SUGGESTIONS - len(found)),
            )
            found += [(row["id"], 0, []) for row in newest]
        result = []
        for person_id, mutual, shared in found:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (person_id,)).fetchone()
            result.append({**public_user(row), "mutual": mutual, "interests": shared})
        return result


# ---------- Reaktioner ----------

def reaction_summaries(conn, kind, ids, viewer_id):
    """Räknar reaktionerna på flera inlägg (kind="post") eller kommentarer (kind="comment")."""
    summaries = {i: {"counts": {}, "mine": None} for i in ids}
    marks = ",".join("?" * len(summaries))
    rows = conn.execute(
        f"SELECT {kind}_id AS target, user_id, emoji FROM {kind}_reactions "
        f"WHERE {kind}_id IN ({marks})",
        list(summaries),
    )
    for row in rows:
        summary = summaries[row["target"]]
        summary["counts"][row["emoji"]] = summary["counts"].get(row["emoji"], 0) + 1
        if row["user_id"] == viewer_id:
            summary["mine"] = row["emoji"]
    if kind == "post":
        add_reactors(conn, summaries, viewer_id)
    return summaries


def add_reactors(conn, summaries, viewer_id):
    """Vilka som reagerat: vänner på alla inlägg, och alla på dina egna. Senaste först."""
    friends = memory.circle(viewer_id) - {viewer_id}
    for summary in summaries.values():
        summary["friends"] = []
        summary["who"] = []
    marks = ",".join("?" * len(summaries))
    rows = conn.execute(
        "SELECT users.*, r.post_id, r.emoji, posts.user_id AS owner FROM post_reactions r "
        "JOIN users ON users.id = r.user_id JOIN posts ON posts.id = r.post_id "
        f"WHERE r.post_id IN ({marks}) ORDER BY r.rowid DESC",
        list(summaries),
    )
    for row in rows:
        reactor = {**public_user(row), "emoji": row["emoji"]}
        summary = summaries[row["post_id"]]
        if row["id"] in friends:
            summary["friends"].append(reactor)
        if row["owner"] == viewer_id:
            summary["who"].append(reactor)


class Reaction(BaseModel):
    emoji: str | None = None  # None tar bort din reaktion


def set_reaction(kind, target_id, user_id, emoji):
    """En reaktion per person: en ny ersätter den gamla."""
    if emoji is not None and emoji not in REACTIONS:
        raise HTTPException(400, "Okänd reaktion")
    missing = "Inlägget finns inte" if kind == "post" else "Kommentaren finns inte"
    with db() as conn:
        require_row(conn, f"{kind}s", target_id, missing)
        conn.execute(f"DELETE FROM {kind}_reactions WHERE {kind}_id = ? AND user_id = ?",
                     (target_id, user_id))
        if emoji:
            conn.execute(f"INSERT INTO {kind}_reactions ({kind}_id, user_id, emoji) VALUES (?, ?, ?)",
                         (target_id, user_id, emoji))
        return reaction_summaries(conn, kind, [target_id], user_id)[target_id]


@app.post("/api/posts/{post_id}/reaction")
def react_to_post(post_id: int, data: Reaction, user=Depends(current_user)):
    return set_reaction("post", post_id, user["id"], data.emoji)


@app.post("/api/comments/{comment_id}/reaction")
def react_to_comment(comment_id: int, data: Reaction, user=Depends(current_user)):
    return set_reaction("comment", comment_id, user["id"], data.emoji)


# ---------- Inlägg ----------

POSTS_SQL = """
    SELECT posts.id AS post_id, posts.text, posts.image, posts.extend, posts.edited_at,
           strftime('%Y-%m-%dT%H:%M:%SZ', posts.created_at) AS created_at,
           (SELECT COUNT(*) FROM comments WHERE comments.post_id = posts.id) AS comment_count,
           users.id, users.username, users.name, users.avatar
    FROM posts JOIN users ON users.id = posts.user_id
"""


ADDITIONS_SQL = """
    SELECT additions.id AS addition_id, additions.post_id, additions.text, additions.image,
           additions.edited_at, strftime('%Y-%m-%dT%H:%M:%SZ', additions.created_at) AS created_at,
           users.id, users.username, users.name, users.avatar
    FROM additions JOIN users ON users.id = additions.user_id
"""


def addition_to_dict(row):
    return {
        "id": row["addition_id"],
        "text": row["text"],
        "image": image_url(row["image"]),
        "created_at": row["created_at"],
        "edited": row["edited_at"] is not None,
        "user": public_user(row),
    }


def additions_for(conn, post_ids):
    additions = {i: [] for i in post_ids}
    marks = ",".join("?" * len(additions))
    for row in conn.execute(
        ADDITIONS_SQL + f"WHERE additions.post_id IN ({marks}) ORDER BY additions.id", list(additions)
    ):
        additions[row["post_id"]].append(addition_to_dict(row))
    return additions


def posts_to_dicts(conn, rows, viewer_id):
    ids = [row["post_id"] for row in rows]
    reactions = reaction_summaries(conn, "post", ids, viewer_id)
    additions = additions_for(conn, ids)
    friend_ids = {row["id"] for row in friends_of(conn, viewer_id)}
    return [{
        "id": row["post_id"],
        "text": row["text"],
        "image": image_url(row["image"]),
        "created_at": row["created_at"],
        "user": public_user(row),
        "comment_count": row["comment_count"],
        "reactions": reactions[row["post_id"]],
        "extend": row["extend"],
        "can_extend": may_extend(row["id"], row["extend"], viewer_id, friend_ids),
        "edited": row["edited_at"] is not None,
        "additions": additions[row["post_id"]],
    } for row in rows]


@app.get("/api/posts")
def list_posts(
    feed: str = "all",
    author: str | None = None,
    before: int | None = None,
    user=Depends(current_user),
):
    """En sida inlägg, nyast först. feed=friends ger dina och vänners.
    before=id ger nästa sida."""
    posts = read_page(feed, author, before, user)
    # Längst ner i flödet har bottarna mer att visa, äldre saker, så att det inte tar slut
    if before is not None and not author and len(posts) < PAGE_SIZE:
        with tick_lock:
            posts = read_page(feed, author, before, user)
            if len(posts) < PAGE_SIZE:
                oldest = posts[-1]["id"] if posts else before
                if add_older_posts(feed, oldest, PAGE_SIZE - len(posts), user):
                    posts = read_page(feed, author, before, user)
    return posts


def add_older_posts(feed, oldest_id, count, viewer):
    with db() as conn:
        row = conn.execute("SELECT created_at FROM posts WHERE id = ?", (oldest_id,)).fetchone()
        if row is None:
            return False
        authors = memory.circle(viewer["id"]) if feed == "friends" else None
        made = bots.older_posts(conn, UPLOADS, authors, row["created_at"], count, viewer["name"])
    for new in made:
        memory.add_post(*new)
    return bool(made)


def read_page(feed, author, before, user):
    with db() as conn:
        last = None  # (tid, id) för det sista inlägget på förra sidan
        if before is not None:
            row = conn.execute("SELECT created_at, id FROM posts WHERE id = ?", (before,)).fetchone()
            if row is None:
                return []
            last = tuple(row)
        if feed == "friends":
            ids = memory.feed(user["id"], last, PAGE_SIZE)
            marks = ",".join("?" * len(ids))
            rows = conn.execute(
                POSTS_SQL + f"WHERE posts.id IN ({marks}) ORDER BY posts.created_at DESC, posts.id DESC", ids
            ).fetchall()
        else:
            conditions, values = [], []
            if author:
                conditions.append("users.username = ?")
                values.append(author)
            if last:
                conditions.append("(posts.created_at, posts.id) < (?, ?)")
                values.extend(last)
            where = "WHERE " + " AND ".join(conditions) + " " if conditions else ""
            rows = conn.execute(
                POSTS_SQL + where + "ORDER BY posts.created_at DESC, posts.id DESC LIMIT ?",
                (*values, PAGE_SIZE)
            ).fetchall()
        return posts_to_dicts(conn, rows, user["id"])


@app.get("/api/updates")
def updates(after: int = 0, feed: str = "all", user=Depends(current_user)):
    """Nya inlägg sedan det översta man har (after)."""
    bot_tick(user)
    page = list_posts(feed=feed, author=None, before=None, user=user)
    ids = [post["id"] for post in page]
    return page[:ids.index(after)] if after in ids else page


class Tempo(BaseModel):
    tempo: str


@app.get("/api/tempo")
def read_tempo(user=Depends(current_user)):
    with db() as conn:
        return {"tempo": get_tempo(conn)}


@app.put("/api/tempo")
def set_tempo(data: Tempo, user=Depends(current_user)):
    if data.tempo not in TEMPOS:
        raise HTTPException(400, "Okänt tempo")
    run_bot_plans()  # tiden som gått räknas med det gamla tempot
    with db() as conn:
        conn.execute("INSERT INTO settings (key, value) VALUES ('tempo', ?) "
                     "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (data.tempo,))
    return {"tempo": data.tempo}


@app.post("/api/posts", status_code=201)
def create_post(
    text: str = Form(""),
    image: UploadFile | None = File(None),
    extend: str = Form("none"),
    user=Depends(current_user),
):
    check_extend(extend)
    text, filename = read_content(text, image, MAX_POST_LENGTH, "Inlägget")
    with db() as conn:
        post_id = conn.execute(
            "INSERT INTO posts (user_id, text, image, extend) VALUES (?, ?, ?, ?)",
            (user["id"], text, filename, extend),
        ).lastrowid
        botlife.on_post(conn, post_id, memory.circle(user["id"]))
        row = conn.execute(POSTS_SQL + "WHERE posts.id = ?", (post_id,)).fetchone()
        result = posts_to_dicts(conn, [row], user["id"])[0]
    memory.add_post(user["id"], post_id)
    return result


@app.get("/api/posts/{post_id}")
def get_post(post_id: int, user=Depends(current_user)):
    with db() as conn:
        require_row(conn, "posts", post_id, "Inlägget finns inte längre")
        row = conn.execute(POSTS_SQL + "WHERE posts.id = ?", (post_id,)).fetchone()
        return posts_to_dicts(conn, [row], user["id"])[0]


@app.put("/api/posts/{post_id}")
def edit_post(
    post_id: int,
    text: str = Form(""),
    image: UploadFile | None = File(None),
    remove_image: bool = Form(False),
    user=Depends(current_user),
):
    with db() as conn:
        post = require_own(conn, "posts", post_id, user["id"], "Inlägget finns inte")
        old_image = edit_content(conn, "posts", post, text, image, remove_image, MAX_POST_LENGTH, "Inlägget")
        row = conn.execute(POSTS_SQL + "WHERE posts.id = ?", (post_id,)).fetchone()
        result = posts_to_dicts(conn, [row], user["id"])[0]
    delete_image(old_image)
    return result


class Extend(BaseModel):
    extend: str


@app.put("/api/posts/{post_id}/extend")
def set_extend(post_id: int, data: Extend, user=Depends(current_user)):
    """Ändrar vem som får bygga vidare, utan att röra text eller bild."""
    check_extend(data.extend)
    with db() as conn:
        require_own(conn, "posts", post_id, user["id"], "Inlägget finns inte")
        conn.execute("UPDATE posts SET extend = ? WHERE id = ?", (data.extend, post_id))
    return {"extend": data.extend}


@app.delete("/api/posts/{post_id}")
def delete_post(post_id: int, user=Depends(current_user)):
    with db() as conn:
        require_own(conn, "posts", post_id, user["id"], "Inlägget finns inte")
        images = conn.execute(
            "SELECT image FROM posts WHERE id = :id "
            "UNION ALL SELECT image FROM comments WHERE post_id = :id "
            "UNION ALL SELECT image FROM additions WHERE post_id = :id",
            {"id": post_id},
        ).fetchall()
        # Kommentarer, reaktioner och tillägg följer med (ON DELETE CASCADE)
        conn.execute("DELETE FROM posts WHERE id = ?", (post_id,))
    memory.remove_post(user["id"], post_id)
    delete_images(images)
    return {"ok": True}


# ---------- Bygg vidare ----------

@app.post("/api/posts/{post_id}/additions", status_code=201)
def create_addition(
    post_id: int,
    text: str = Form(""),
    image: UploadFile | None = File(None),
    user=Depends(current_user),
):
    with db() as conn:
        post = require_row(conn, "posts", post_id, "Inlägget finns inte")
        friend_ids = {row["id"] for row in friends_of(conn, user["id"])}
        if not may_extend(post["user_id"], post["extend"], user["id"], friend_ids):
            raise HTTPException(403, "Du får inte bygga vidare på det här inlägget")
        text, filename = read_content(text, image, MAX_POST_LENGTH, "Tillägget")
        addition_id = conn.execute(
            "INSERT INTO additions (post_id, user_id, text, image) VALUES (?, ?, ?, ?)",
            (post_id, user["id"], text, filename),
        ).lastrowid
        row = conn.execute(ADDITIONS_SQL + "WHERE additions.id = ?", (addition_id,)).fetchone()
        return addition_to_dict(row)


@app.put("/api/additions/{addition_id}")
def edit_addition(
    addition_id: int,
    text: str = Form(""),
    image: UploadFile | None = File(None),
    remove_image: bool = Form(False),
    user=Depends(current_user),
):
    with db() as conn:
        addition = require_own(conn, "additions", addition_id, user["id"], "Tillägget finns inte")
        old_image = edit_content(conn, "additions", addition, text, image, remove_image,
                                 MAX_POST_LENGTH, "Tillägget")
        row = conn.execute(ADDITIONS_SQL + "WHERE additions.id = ?", (addition_id,)).fetchone()
        result = addition_to_dict(row)
    delete_image(old_image)
    return result


@app.delete("/api/additions/{addition_id}")
def delete_addition(addition_id: int, user=Depends(current_user)):
    """Tas bort av den som skrev tillägget, eller av den som äger inlägget."""
    with db() as conn:
        addition = require_row(conn, "additions", addition_id, "Tillägget finns inte")
        post = require_row(conn, "posts", addition["post_id"], "Inlägget finns inte")
        if user["id"] not in (addition["user_id"], post["user_id"]):
            raise HTTPException(403, "Du får inte ta bort det här tillägget")
        conn.execute("DELETE FROM additions WHERE id = ?", (addition_id,))
    delete_image(addition["image"])
    return {"ok": True}


# ---------- Kommentarer och svar ----------

COMMENTS_SQL = """
    SELECT comments.id AS comment_id, comments.parent_id, comments.text, comments.image, comments.edited_at,
           strftime('%Y-%m-%dT%H:%M:%SZ', comments.created_at) AS created_at,
           users.id, users.username, users.name, users.avatar
    FROM comments JOIN users ON users.id = comments.user_id
"""


def comments_to_dicts(conn, rows, viewer_id):
    reactions = reaction_summaries(conn, "comment", [row["comment_id"] for row in rows], viewer_id)
    return [{
        "id": row["comment_id"],
        "parent_id": row["parent_id"],
        "text": row["text"],
        "image": image_url(row["image"]),
        "created_at": row["created_at"],
        "user": public_user(row),
        "reactions": reactions[row["comment_id"]],
        "edited": row["edited_at"] is not None,
    } for row in rows]


@app.get("/api/posts/{post_id}/comments")
def list_comments(post_id: int, user=Depends(current_user)):
    """Kommentarerna på ett inlägg, äldst först, med svaren under sin kommentar."""
    with db() as conn:
        require_row(conn, "posts", post_id, "Inlägget finns inte")
        return comment_threads(conn, post_id, user["id"])


def comment_threads(conn, post_id, viewer_id):
    rows = conn.execute(
        COMMENTS_SQL + "WHERE comments.post_id = ? ORDER BY comments.id", (post_id,)
    ).fetchall()
    comments = comments_to_dicts(conn, rows, viewer_id)
    threads = {c["id"]: c | {"replies": []} for c in comments if c["parent_id"] is None}
    for comment in comments:
        if comment["parent_id"] is not None:
            threads[comment["parent_id"]]["replies"].append(comment)
    return list(threads.values())


@app.post("/api/posts/{post_id}/comments", status_code=201)
def create_comment(
    post_id: int,
    text: str = Form(""),
    parent_id: int | None = Form(None),
    image: UploadFile | None = File(None),
    user=Depends(current_user),
):
    with db() as conn:
        require_row(conn, "posts", post_id, "Inlägget finns inte")
        if parent_id is not None:
            parent = require_row(conn, "comments", parent_id, "Kommentaren finns inte")
            if parent["post_id"] != post_id:
                raise HTTPException(404, "Kommentaren finns inte")
            parent_id = parent["parent_id"] or parent_id  # svar på ett svar hamnar i samma tråd
        text, filename = read_content(text, image, MAX_COMMENT_LENGTH, "Kommentaren")
        comment_id = conn.execute(
            "INSERT INTO comments (post_id, parent_id, user_id, text, image) VALUES (?, ?, ?, ?, ?)",
            (post_id, parent_id, user["id"], text, filename),
        ).lastrowid
        botlife.on_comment(conn, comment_id, memory.circle(user["id"]))
        row = conn.execute(COMMENTS_SQL + "WHERE comments.id = ?", (comment_id,)).fetchone()
        return comments_to_dicts(conn, [row], user["id"])[0]


@app.put("/api/comments/{comment_id}")
def edit_comment(
    comment_id: int,
    text: str = Form(""),
    image: UploadFile | None = File(None),
    remove_image: bool = Form(False),
    user=Depends(current_user),
):
    with db() as conn:
        comment = require_own(conn, "comments", comment_id, user["id"], "Kommentaren finns inte")
        old_image = edit_content(conn, "comments", comment, text, image, remove_image,
                                 MAX_COMMENT_LENGTH, "Kommentaren")
        row = conn.execute(COMMENTS_SQL + "WHERE comments.id = ?", (comment_id,)).fetchone()
        result = comments_to_dicts(conn, [row], user["id"])[0]
    delete_image(old_image)
    return result


@app.delete("/api/comments/{comment_id}")
def delete_comment(comment_id: int, user=Depends(current_user)):
    with db() as conn:
        require_own(conn, "comments", comment_id, user["id"], "Kommentaren finns inte")
        images = conn.execute(
            "SELECT image FROM comments WHERE id = ? OR parent_id = ?", (comment_id, comment_id)
        ).fetchall()
        conn.execute("DELETE FROM comments WHERE id = ?", (comment_id,))  # svaren följer med
    delete_images(images)
    return {"ok": True}


# ---------- Aviseringar och automatisk uppdatering ----------

def list_notices(conn, user_id):
    """Dina aviseringar, senaste först. Reaktioner på samma sak samlas i en."""
    rows = conn.execute("""
        SELECT n.id AS notice_id, n.kind, n.post_id, n.comment_id, n.seen,
               strftime('%Y-%m-%dT%H:%M:%SZ', n.created_at) AS happened,
               COALESCE(pr.emoji, cr.emoji) AS emoji,
               COALESCE(additions.text, comments.text, posts.text, '') AS about,
               users.id, users.username, users.name, users.avatar
        FROM notifications n
        JOIN users ON users.id = n.actor_id
        LEFT JOIN posts ON posts.id = n.post_id
        LEFT JOIN comments ON comments.id = n.comment_id
        LEFT JOIN additions ON additions.id = n.addition_id
        LEFT JOIN post_reactions pr ON n.kind = 'reaction' AND n.comment_id IS NULL
            AND pr.post_id = n.post_id AND pr.user_id = n.actor_id
        LEFT JOIN comment_reactions cr ON n.kind = 'reaction'
            AND cr.comment_id = n.comment_id AND cr.user_id = n.actor_id
        WHERE n.user_id = ? ORDER BY n.id DESC LIMIT 300
    """, (user_id,)).fetchall()
    notices = {}
    for row in rows:
        together = row["kind"] == "reaction"
        key = (row["post_id"], row["comment_id"]) if together else row["notice_id"]
        notice = notices.setdefault(key, {
            "id": row["notice_id"], "kind": row["kind"], "post_id": row["post_id"],
            "comment_id": row["comment_id"], "created_at": row["happened"],
            "text": row["about"][:80], "users": [], "emojis": [], "unread": False,
        })
        notice["users"].append(public_user(row))
        if row["emoji"] and row["emoji"] not in notice["emojis"]:
            notice["emojis"].append(row["emoji"])
        notice["unread"] = notice["unread"] or not row["seen"]
    return list(notices.values())


@app.get("/api/notifications")
def notifications(user=Depends(current_user)):
    with db() as conn:
        return list_notices(conn, user["id"])[:50]


class Seen(BaseModel):
    upto: int


@app.post("/api/notifications/seen")
def see_notifications(data: Seen, user=Depends(current_user)):
    with db() as conn:
        conn.execute("UPDATE notifications SET seen = 1 WHERE user_id = ? AND id <= ?", (user["id"], data.upto))
    return {"ok": True}


def number_list(text):
    return [int(number) for number in text.split(",") if re.fullmatch(r"[0-9]{1,15}", number)][:60]


@app.get("/api/live")
def live(posts: str = "", comments: str = "", after: int | None = None, profile: str | None = None,
         user=Depends(current_user)):
    """Det sidan frågar efter var femte sekund.
    posts = inläggen som syns, comments = de vars kommentarer är öppna, after = senaste aviseringen man har."""
    run_bot_plans()
    ids, open_ids = number_list(posts), number_list(comments)
    with db() as conn:
        marks = ",".join("?" * len(ids))
        rows = conn.execute(POSTS_SQL + f"WHERE posts.id IN ({marks})", ids).fetchall()
        shown = posts_to_dicts(conn, rows, user["id"])
        for post in shown:
            if post["id"] in open_ids:
                post["comments"] = comment_threads(conn, post["id"], user["id"])
        notices = list_notices(conn, user["id"])
        person = conn.execute("SELECT id FROM users WHERE username = ?", (profile,)).fetchone()
        return {
            "posts": shown,
            "unread": sum(notice["unread"] for notice in notices),
            "latest": max((notice["id"] for notice in notices), default=0),
            "news": [n for n in notices if after is not None and n["id"] > after and n["unread"]],
            "requests": friend_requests(user),
            "friend_status": friend_status(conn, user["id"], person["id"]) if person else None,
        }


# ---------- Händelser (stories) ----------

@app.get("/api/stories")
def list_stories(feed: str = "all", user=Depends(current_user)):
    """Händelser från det senaste dygnet, samlade per person."""
    with db() as conn:
        rows = conn.execute("""
            SELECT stories.id AS story_id, stories.text, stories.image,
                   strftime('%Y-%m-%dT%H:%M:%SZ', stories.created_at) AS created_at,
                   EXISTS (SELECT 1 FROM story_views
                           WHERE story_id = stories.id AND user_id = ?) AS seen,
                   users.id, users.username, users.name, users.avatar
            FROM stories JOIN users ON users.id = stories.user_id
            WHERE stories.created_at > datetime('now', '-1 day')
            ORDER BY stories.id
        """, (user["id"],)).fetchall()
    if feed == "friends":
        circle = memory.circle(user["id"])
        rows = [row for row in rows if row["id"] in circle]
    groups = {}
    for row in rows:
        group = groups.setdefault(row["id"], {"user": public_user(row), "stories": []})
        group["stories"].append({
            "id": row["story_id"],
            "text": row["text"],
            "image": image_url(row["image"]),
            "created_at": row["created_at"],
            "seen": bool(row["seen"]),
        })
    # Din egen först, sedan den som lagt ut senast
    return sorted(
        groups.values(),
        key=lambda g: (g["user"]["id"] == user["id"], g["stories"][-1]["created_at"], g["stories"][-1]["id"]),
        reverse=True,
    )


@app.post("/api/stories", status_code=201)
def create_story(
    text: str = Form(""),
    image: UploadFile | None = File(None),
    user=Depends(current_user),
):
    text, filename = read_content(text, image, MAX_STORY_LENGTH, "Texten i en händelse")
    with db() as conn:
        story_id = conn.execute(
            "INSERT INTO stories (user_id, text, image) VALUES (?, ?, ?)",
            (user["id"], text, filename),
        ).lastrowid
    return {"id": story_id}


@app.post("/api/stories/{story_id}/view")
def view_story(story_id: int, user=Depends(current_user)):
    """Kommer ihåg att du sett händelsen."""
    with db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO story_views (story_id, user_id) "
            "SELECT id, ? FROM stories WHERE id = ?",
            (user["id"], story_id),
        )
    return {"ok": True}


@app.delete("/api/stories/{story_id}")
def delete_story(story_id: int, user=Depends(current_user)):
    with db() as conn:
        row = conn.execute(
            "SELECT image FROM stories WHERE id = ? AND user_id = ?", (story_id, user["id"])
        ).fetchone()
        if row is None:
            raise HTTPException(404, "Händelsen finns inte")
        conn.execute("DELETE FROM stories WHERE id = ?", (story_id,))
    delete_image(row["image"])
    return {"ok": True}


# ---------- Profil och sök ----------

def profile_to_dict(conn, row, viewer):
    profile = public_user(row) | {
        "cover": image_url(row["cover"]),
        "bio": row["bio"],
        "mood": row["mood"],
        "interests": row["interests"].split(",") if row["interests"] else [],
        "is_me": row["id"] == viewer["id"],
        "friend_status": friend_status(conn, viewer["id"], row["id"]),
        "friends": [public_user(friend) for friend in friends_of(conn, row["id"])],
        "show_likes": bool(row["show_likes"]),
    }
    profile["can_see_likes"] = profile["is_me"] or profile["show_likes"]
    if profile["is_me"]:
        profile["interest_options"] = INTERESTS
    return profile


@app.get("/api/users/{username}")
def get_profile(username: str, user=Depends(current_user)):
    run_bot_plans()  # har boten hunnit svara på vänförfrågan?
    with db() as conn:
        return profile_to_dict(conn, user_by_name(conn, username), user)


@app.get("/api/users/{username}/likes")
def liked_posts(username: str, user=Depends(current_user)):
    """Inläggen en person gett ❤️, senast gillade först."""
    with db() as conn:
        person = user_by_name(conn, username)
        if person["id"] != user["id"] and not person["show_likes"]:
            raise HTTPException(403, "Gillade inlägg är dolda")
        rows = conn.execute(
            POSTS_SQL + "JOIN post_reactions ON post_reactions.post_id = posts.id "
            "WHERE post_reactions.user_id = ? AND post_reactions.emoji = ? "
            "ORDER BY post_reactions.rowid DESC LIMIT 100",
            (person["id"], LIKE_EMOJI),
        ).fetchall()
        return posts_to_dicts(conn, rows, user["id"])


class ShowLikes(BaseModel):
    show: bool


@app.put("/api/settings/likes")
def set_show_likes(data: ShowLikes, user=Depends(current_user)):
    with db() as conn:
        conn.execute("UPDATE users SET show_likes = ? WHERE id = ?", (data.show, user["id"]))
    return {"show_likes": data.show}


@app.post("/api/profile")
def update_profile(
    name: str = Form(""),
    bio: str = Form(""),
    mood: str = Form(""),
    interests: list[str] = Form([]),
    avatar: UploadFile | None = File(None),
    cover: UploadFile | None = File(None),
    user=Depends(current_user),
):
    name = clean_name(name)
    bio = clean_text(bio, MAX_BIO_LENGTH, "Beskrivningen")
    mood = clean_text(mood, MAX_MOOD_LENGTH, "Humöret")
    chosen = ",".join(i for i in INTERESTS if i in interests)
    # Kontrollera båda bilderna innan något sparas
    images = {column: read_image(upload)
              for column, upload in (("avatar", avatar), ("cover", cover)) if has_file(upload)}

    with db() as conn:
        old = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
        conn.execute(
            "UPDATE users SET name = ?, bio = ?, mood = ?, interests = ? WHERE id = ?",
            (name, bio, mood, chosen, user["id"]),
        )
        for column, image in images.items():
            conn.execute(f"UPDATE users SET {column} = ? WHERE id = ?", (write_image(image), user["id"]))
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
        result = profile_to_dict(conn, row, user)
    memory.sync_interests(user["id"])
    for column in images:
        delete_image(old[column])
    return result


@app.get("/api/search")
def search(q: str = "", user=Depends(current_user)):
    q = q.strip().lstrip("@").casefold()
    if not q:
        return []
    with db() as conn:
        # SQLites egen LIKE förstår inte att Å och å är samma, så vi använder Pythons
        conn.create_function("casefold", 1, str.casefold)
        rows = conn.execute(
            "SELECT * FROM users WHERE instr(casefold(name), ?) > 0 OR instr(username, ?) > 0 "
            "ORDER BY name LIMIT 20",
            (q, q),
        ).fetchall()
    return [public_user(row) for row in rows]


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
