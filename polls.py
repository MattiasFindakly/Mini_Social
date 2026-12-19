"""Omröstningar: ett inlägg med 2–5 svar att välja mellan."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from core import clean_text, current_user, db, public_user, require_row
from memory import memory

MAX_OPTIONS = 5
MAX_OPTION_LENGTH = 80

POLL_SQL = """
    CREATE TABLE IF NOT EXISTS poll_options (
        id INTEGER PRIMARY KEY,
        post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
        text TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS poll_options_post ON poll_options(post_id);
    CREATE TABLE IF NOT EXISTS poll_votes (
        post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        option_id INTEGER NOT NULL REFERENCES poll_options(id) ON DELETE CASCADE,
        PRIMARY KEY (post_id, user_id)  -- en röst var
    );
    CREATE INDEX IF NOT EXISTS poll_votes_option ON poll_votes(option_id);
"""

router = APIRouter(prefix="/api/posts")


def clean_options(options, text):
    """Svarsalternativen, utan tomma rader. [] om det inte är en omröstning."""
    options = [clean_text(option, MAX_OPTION_LENGTH, "Ett svar") for option in options]
    options = [option for option in options if option]
    if not options:
        return []
    if not text.strip():
        raise HTTPException(400, "Skriv en fråga")
    if not 2 <= len(options) <= MAX_OPTIONS:
        raise HTTPException(400, f"En omröstning ska ha 2 till {MAX_OPTIONS} svar")
    if len({option.lower() for option in options}) < len(options):
        raise HTTPException(400, "Två svar är likadana")
    return options


def add_options(conn, post_id, options):
    conn.executemany("INSERT INTO poll_options (post_id, text) VALUES (?, ?)", [(post_id, text) for text in options])


def polls_for(conn, post_ids, viewer_id):
    """{inläggs-id: omröstningen}, bara för inlägg som har en. Vänners röster syns, på ens egna allas."""
    marks = ",".join("?" * len(post_ids))
    options, polls = {}, {}
    for row in conn.execute(f"SELECT * FROM poll_options WHERE post_id IN ({marks}) ORDER BY id", post_ids):
        poll = polls.setdefault(row["post_id"], {"options": [], "total": 0, "mine": None})
        options[row["id"]] = {"id": row["id"], "text": row["text"], "votes": 0, "people": []}
        poll["options"].append(options[row["id"]])
    if not polls:
        return polls
    friends = memory.circle(viewer_id)
    marks = ",".join("?" * len(polls))
    for row in conn.execute(
            "SELECT users.id, users.username, users.name, users.avatar, v.post_id, v.option_id, posts.user_id AS owner "
            "FROM poll_votes v JOIN users ON users.id = v.user_id JOIN posts ON posts.id = v.post_id "
            f"WHERE v.post_id IN ({marks}) ORDER BY v.rowid DESC", list(polls)):
        polls[row["post_id"]]["total"] += 1
        option = options[row["option_id"]]
        option["votes"] += 1
        if row["id"] == viewer_id:
            polls[row["post_id"]]["mine"] = row["option_id"]
        if row["id"] in friends or row["id"] == viewer_id or row["owner"] == viewer_id:
            option["people"].append(public_user(row))
    return polls


def set_vote(conn, post_id, user_id, option_id):
    """Röstar, byter röst eller (option_id None) tar tillbaka den."""
    conn.execute("DELETE FROM poll_votes WHERE post_id = ? AND user_id = ?", (post_id, user_id))
    if option_id is not None:
        conn.execute("INSERT INTO poll_votes (post_id, user_id, option_id) VALUES (?, ?, ?)",
                     (post_id, user_id, option_id))


class Vote(BaseModel):
    option: int | None = None


@router.put("/{post_id}/vote")
def vote(post_id: int, data: Vote, user=Depends(current_user)):
    with db() as conn:
        require_row(conn, "posts", post_id, "Inlägget finns inte längre")
        if data.option is not None and not conn.execute(
                "SELECT 1 FROM poll_options WHERE id = ? AND post_id = ?", (data.option, post_id)).fetchone():
            raise HTTPException(400, "Svaret finns inte")
        set_vote(conn, post_id, user["id"], data.option)
        return polls_for(conn, [post_id], user["id"]).get(post_id)
