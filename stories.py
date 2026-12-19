"""Händelser: försvinner efter ett dygn. Svar på dem hamnar i chatten."""
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

import bot_stories
import chat
from bot_clock import speed, tick_lock
from core import clean_text, current_user, db, delete_image, image_url, public_user, read_content
from memory import memory

MAX_STORY_LENGTH = 200
MAX_REPLY_LENGTH = 500

router = APIRouter(prefix="/api/stories")


@router.get("")
def list_stories(feed: str = "all", user=Depends(current_user)):
    """Händelser från det senaste dygnet, samlade per person."""
    with tick_lock, db() as conn:
        if speed(conn):  # inte när bottarna är pausade
            bot_stories.fill(conn)
        rows = conn.execute("""
            SELECT stories.id AS story_id, stories.text, stories.image,
                   strftime('%Y-%m-%dT%H:%M:%SZ', stories.created_at) AS created_at,
                   EXISTS (SELECT 1 FROM story_views
                           WHERE story_id = stories.id AND user_id = ?) AS seen,
                   users.id, users.username, users.name, users.avatar
            FROM stories JOIN users ON users.id = stories.user_id
            WHERE stories.created_at > datetime('now', '-1 day')
            ORDER BY stories.created_at, stories.id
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


@router.post("", status_code=201)
def create_story(
    text: str = Form(""),
    image: UploadFile | None = File(None),
    words: str = Form(""),  # det som står på bilden, så att bottarna vet vad den handlar om
    user=Depends(current_user),
):
    text, filename = read_content(text, image, MAX_STORY_LENGTH, "Texten i en händelse")
    with db() as conn:
        story_id = conn.execute(
            "INSERT INTO stories (user_id, text, image) VALUES (?, ?, ?)",
            (user["id"], text, filename),
        ).lastrowid
        bot_stories.on_story(conn, story_id, user["id"], (text + " " + words[:500]).strip(), memory.circle(user["id"]))
    return {"id": story_id}


@router.post("/{story_id}/view")
def view_story(story_id: int, user=Depends(current_user)):
    """Kommer ihåg att du sett händelsen."""
    with db() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO story_views (story_id, user_id) "
            "SELECT id, ? FROM stories WHERE id = ?",
            (user["id"], story_id),
        )
    return {"ok": True}


@router.delete("/{story_id}")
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


@router.post("/{story_id}/reply", status_code=201)
def reply_to_story(story_id: int, text: str = Form(""), user=Depends(current_user)):
    """Ett svar eller en emoji. Hamnar i chatten med den som lagt ut händelsen."""
    text = clean_text(text, MAX_REPLY_LENGTH, "Svaret")
    if not text:
        raise HTTPException(400, "Skriv något")
    with db() as conn:
        story = conn.execute("SELECT user_id FROM stories WHERE id = ? AND created_at > datetime('now', '-1 day')",
                             (story_id,)).fetchone()
        if story is None:
            raise HTTPException(404, "Händelsen har försvunnit")
        if story["user_id"] == user["id"]:
            raise HTTPException(400, "Du kan inte svara på din egen händelse")
        chat.add_message(conn, user["id"], story["user_id"], text, story_id=story_id)
    return {"ok": True}
