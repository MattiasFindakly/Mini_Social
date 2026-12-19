"""Privata meddelanden mellan två personer."""
import time

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

import botlife
from bot_clock import run_bot_plans, speed
from core import (REACTIONS, current_user, db, delete_image, friend_status, image_url, public_user, read_content,
                  require_row, user_by_name)
from memory import memory

MAX_MESSAGE_LENGTH = 2000
PAGE = 50  # meddelanden som hämtas åt gången
TYPING_SECONDS = 5

CHAT_SQL = """
    CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        from_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        to_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        text TEXT NOT NULL DEFAULT '',
        image TEXT,
        to_story INTEGER NOT NULL DEFAULT 0,  -- 1 = svar på en händelse, även när den försvunnit
        story_id INTEGER REFERENCES stories(id) ON DELETE SET NULL,
        deleted INTEGER NOT NULL DEFAULT 0,
        hidden INTEGER NOT NULL DEFAULT 0,    -- 1 = mottagaren har tagit bort förfrågan
        read_at TEXT,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE INDEX IF NOT EXISTS messages_from ON messages(from_id, to_id, id);
    CREATE INDEX IF NOT EXISTS messages_to ON messages(to_id, from_id, id);
    CREATE TABLE IF NOT EXISTS message_reactions (
        message_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        emoji TEXT NOT NULL,
        PRIMARY KEY (message_id, user_id)
    );
    -- Vem som har godkänt att få meddelanden från någon som inte är en vän
    CREATE TABLE IF NOT EXISTS chat_ok (
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        other_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        PRIMARY KEY (user_id, other_id)
    );
"""

router = APIRouter(prefix="/api")
typing = {}  # (från, till) -> när den senast skrev. Behöver inte sparas i databasen.


def is_request(conn, user_id, other_id):
    """En förfrågan: ni är inte vänner, och du har varken svarat eller godkänt."""
    return conn.execute("""
        SELECT NOT EXISTS (SELECT 1 FROM friendships WHERE accepted AND from_id IN (:a, :b) AND to_id IN (:a, :b))
           AND NOT EXISTS (SELECT 1 FROM chat_ok WHERE user_id = :a AND other_id = :b)
           AND NOT EXISTS (SELECT 1 FROM messages WHERE from_id = :a AND to_id = :b)
    """, {"a": user_id, "b": other_id}).fetchone()[0] == 1


def who_is_typing(conn, user_id):
    """Alla som skriver till dig just nu, människor och bottar."""
    now = time.monotonic()
    people = {sender for (sender, to), when in list(typing.items()) if to == user_id and now - when < TYPING_SECONDS}
    return people | botlife.typing_to(conn, user_id, TYPING_SECONDS * speed(conn))


def messages_to_dicts(conn, rows, user_id):
    marks = ",".join("?" * len(rows))
    reactions = {row["id"]: {"counts": {}, "mine": None} for row in rows}
    for row in conn.execute(f"SELECT * FROM message_reactions WHERE message_id IN ({marks})", list(reactions)):
        counts = reactions[row["message_id"]]["counts"]
        counts[row["emoji"]] = counts.get(row["emoji"], 0) + 1
        if row["user_id"] == user_id:
            reactions[row["message_id"]]["mine"] = row["emoji"]

    def story(row):
        if not row["to_story"]:
            return None
        found = conn.execute("SELECT id, text, image FROM stories WHERE id = ? AND created_at > datetime('now', '-1 day')",
                             (row["story_id"],)).fetchone()
        return {"id": found["id"], "text": found["text"], "image": image_url(found["image"])} if found else {"id": None}

    return [{
        "id": row["id"],
        "mine": row["from_id"] == user_id,
        "text": row["text"],
        "image": image_url(row["image"]),
        "deleted": bool(row["deleted"]),
        "created_at": row["created_at"].replace(" ", "T") + "Z",
        "story": story(row),
        "reactions": reactions[row["id"]],
    } for row in rows]


def read_messages(conn, user_id, other_id, before=None):
    """De senaste meddelandena mellan er, äldst först."""
    rows = conn.execute("""
        SELECT * FROM messages WHERE ((from_id = :me AND to_id = :other)
                                      OR (from_id = :other AND to_id = :me AND NOT hidden))
        AND id < :before ORDER BY id DESC LIMIT :limit
    """, {"me": user_id, "other": other_id, "before": before or 2 ** 62, "limit": PAGE + 1}).fetchall()
    return messages_to_dicts(conn, rows[:PAGE][::-1], user_id), len(rows) > PAGE


def chat_list(conn, user_id, typing_now=()):
    """Alla du chattar med, den senaste först."""
    rows = conn.execute("""
        SELECT users.id, users.username, users.name, users.avatar, chats.unread, chats.sent,
               m.text, m.image, m.deleted, m.to_story, m.from_id,
               strftime('%Y-%m-%dT%H:%M:%SZ', m.created_at) AS happened
        FROM (SELECT CASE WHEN from_id = :me THEN to_id ELSE from_id END AS other, MAX(id) AS last,
                     SUM(to_id = :me AND read_at IS NULL) AS unread, SUM(from_id = :me) AS sent
              FROM messages WHERE from_id = :me OR (to_id = :me AND NOT hidden) GROUP BY other) chats
        JOIN messages m ON m.id = chats.last
        JOIN users ON users.id = chats.other
        ORDER BY chats.last DESC
    """, {"me": user_id}).fetchall()
    fine = memory.circle(user_id)
    fine.update(row["other_id"] for row in conn.execute("SELECT other_id FROM chat_ok WHERE user_id = ?", (user_id,)))
    return [{
        "user": public_user(row),
        "last": {"mine": row["from_id"] == user_id, "text": row["text"][:100], "image": bool(row["image"]),
                 "deleted": bool(row["deleted"]), "story": bool(row["to_story"]), "created_at": row["happened"]},
        "unread": row["unread"],
        "request": not row["sent"] and row["id"] not in fine,
        "typing": row["id"] in typing_now,
    } for row in rows]


def news(conn, user_id, after):
    """Till sidans uppdatering: olästa chattar, och nya meddelanden sedan after (None = första gången)."""
    unread = conn.execute("SELECT COUNT(DISTINCT from_id) FROM messages WHERE to_id = ? AND read_at IS NULL "
                          "AND NOT hidden AND NOT deleted", (user_id,)).fetchone()[0]
    latest = conn.execute("SELECT MAX(id) FROM messages WHERE to_id = ?", (user_id,)).fetchone()[0] or 0
    rows = [] if after is None else conn.execute(
        "SELECT users.*, m.text AS message, m.image AS picture, m.to_story FROM messages m "
        "JOIN users ON users.id = m.from_id WHERE m.to_id = ? AND m.id > ? AND m.read_at IS NULL "
        "AND NOT m.hidden AND NOT m.deleted ORDER BY m.id DESC LIMIT 20", (user_id, after)).fetchall()
    return {"unread": unread, "latest": latest,
            "news": [{"user": public_user(row), "text": row["message"][:100], "image": bool(row["picture"]),
                      "story": bool(row["to_story"])} for row in rows]}


def add_message(conn, user_id, other_id, text, image=None, story_id=None):
    message_id = conn.execute(
        "INSERT INTO messages (from_id, to_id, text, image, to_story, story_id) VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, other_id, text, image, story_id is not None, story_id)).lastrowid
    typing.pop((user_id, other_id), None)
    botlife.on_message(conn, message_id)
    return message_id


def message_dict(conn, message_id, user_id):
    row = conn.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
    return messages_to_dicts(conn, [row], user_id)[0]


@router.get("/chats")
def chats(open: str | None = None, user=Depends(current_user)):
    """Listan, och meddelandena i den chatt som är öppen. Den räknas då som läst."""
    run_bot_plans()
    with db() as conn:
        current = None
        if open:
            other = user_by_name(conn, open)
            conn.execute("UPDATE messages SET read_at = CURRENT_TIMESTAMP "
                         "WHERE from_id = ? AND to_id = ? AND read_at IS NULL", (other["id"], user["id"]))
        typing_now = who_is_typing(conn, user["id"])
        if open:
            messages, more = read_messages(conn, user["id"], other["id"])
            last = conn.execute("SELECT read_at FROM messages WHERE from_id = ? AND to_id = ? ORDER BY id DESC LIMIT 1",
                                (user["id"], other["id"])).fetchone()
            current = {
                "user": public_user(other),
                "messages": messages,
                "more": more,
                "friend_status": friend_status(conn, user["id"], other["id"]),
                "request": bool(messages) and is_request(conn, user["id"], other["id"]),
                # Den andra får välja i lugn och ro: "Sett" syns först när förfrågan är godkänd
                "seen": bool(last and last["read_at"]) and not is_request(conn, other["id"], user["id"]),
                "typing": other["id"] in typing_now,
            }
        return {"chats": chat_list(conn, user["id"], typing_now), "open": current}


@router.get("/chats/{username}/older")
def older_messages(username: str, before: int, user=Depends(current_user)):
    with db() as conn:
        messages, more = read_messages(conn, user["id"], user_by_name(conn, username)["id"], before)
        return {"messages": messages, "more": more}


@router.post("/chats/{username}", status_code=201)
def send_message(username: str, text: str = Form(""), image: UploadFile | None = File(None),
                 user=Depends(current_user)):
    with db() as conn:
        other = user_by_name(conn, username)
        if other["id"] == user["id"]:
            raise HTTPException(400, "Du kan inte skriva till dig själv")
        text, filename = read_content(text, image, MAX_MESSAGE_LENGTH, "Meddelandet")
        return message_dict(conn, add_message(conn, user["id"], other["id"], text, filename), user["id"])


@router.post("/chats/{username}/typing")
def set_typing(username: str, user=Depends(current_user)):
    with db() as conn:
        typing[user["id"], user_by_name(conn, username)["id"]] = time.monotonic()
    return {"ok": True}


@router.post("/chats/{username}/accept")
def accept_chat(username: str, user=Depends(current_user)):
    with db() as conn:
        conn.execute("INSERT OR IGNORE INTO chat_ok (user_id, other_id) VALUES (?, ?)",
                     (user["id"], user_by_name(conn, username)["id"]))
    return {"ok": True}


@router.delete("/chats/{username}")
def decline_chat(username: str, user=Depends(current_user)):
    """Tar bort en förfrågan. Den som skrev får inte veta något."""
    with db() as conn:
        other = user_by_name(conn, username)
        if not is_request(conn, user["id"], other["id"]):
            raise HTTPException(400, "Bara förfrågningar går att ta bort")
        conn.execute("UPDATE messages SET hidden = 1 WHERE from_id = ? AND to_id = ?", (other["id"], user["id"]))
    return {"ok": True}


def require_message(conn, message_id, user_id):
    """Ett meddelande som du har skickat eller fått."""
    row = require_row(conn, "messages", message_id, "Meddelandet finns inte")
    if user_id not in (row["from_id"], row["to_id"]):
        raise HTTPException(404, "Meddelandet finns inte")
    return row


@router.delete("/messages/{message_id}")
def delete_message(message_id: int, user=Depends(current_user)):
    with db() as conn:
        row = require_message(conn, message_id, user["id"])
        if row["from_id"] != user["id"]:
            raise HTTPException(403, "Du kan bara ta bort dina egna meddelanden")
        conn.execute("UPDATE messages SET deleted = 1, text = '', image = NULL, to_story = 0, story_id = NULL "
                     "WHERE id = ?", (message_id,))
        conn.execute("DELETE FROM message_reactions WHERE message_id = ?", (message_id,))
        result = message_dict(conn, message_id, user["id"])
    delete_image(row["image"])
    return result


class MessageReaction(BaseModel):
    emoji: str | None = None


@router.post("/messages/{message_id}/reaction")
def react_to_message(message_id: int, data: MessageReaction, user=Depends(current_user)):
    if data.emoji is not None and data.emoji not in REACTIONS:
        raise HTTPException(400, "Okänd reaktion")
    with db() as conn:
        if require_message(conn, message_id, user["id"])["deleted"]:
            raise HTTPException(400, "Meddelandet är borttaget")
        conn.execute("DELETE FROM message_reactions WHERE message_id = ? AND user_id = ?", (message_id, user["id"]))
        if data.emoji:
            conn.execute("INSERT INTO message_reactions (message_id, user_id, emoji) VALUES (?, ?, ?)",
                         (message_id, user["id"], data.emoji))
        return message_dict(conn, message_id, user["id"])
