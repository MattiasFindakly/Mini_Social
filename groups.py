"""Grupper: öppna eller privata. Inlägg i en privat grupp syns bara för medlemmarna."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

import bot_groups
from core import (clean_text, current_user, db, delete_images, is_member, public_user, require_row,
                  user_by_name)
from memory import memory

MAX_NAME = 40
MAX_DESCRIPTION = 300

GROUP_SQL = """
    CREATE TABLE IF NOT EXISTS user_groups (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL COLLATE NOCASE UNIQUE,
        icon TEXT NOT NULL DEFAULT '👥',
        description TEXT NOT NULL DEFAULT '',
        private INTEGER NOT NULL DEFAULT 0,
        political INTEGER NOT NULL DEFAULT 0,
        owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS group_members (
        group_id INTEGER NOT NULL REFERENCES user_groups(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        accepted INTEGER NOT NULL DEFAULT 1,  -- 0 = har frågat, väntar på svar
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (group_id, user_id)
    );
    CREATE INDEX IF NOT EXISTS group_members_user ON group_members(user_id);
"""
# Körs när kolumnerna posts.group_id och notifications.group_id finns
GROUP_TRIGGERS = """
    CREATE INDEX IF NOT EXISTS posts_group ON posts(group_id, created_at, id);
    -- Någon vill gå med i din privata grupp
    CREATE TRIGGER IF NOT EXISTS notify_group_request AFTER INSERT ON group_members WHEN NOT NEW.accepted BEGIN
        INSERT INTO notifications (user_id, actor_id, kind, group_id)
        SELECT users.id, NEW.user_id, 'group_request', NEW.group_id
        FROM user_groups JOIN users ON users.id = user_groups.owner_id
        WHERE user_groups.id = NEW.group_id AND NOT users.is_bot;
    END;
    -- Du har blivit insläppt
    CREATE TRIGGER IF NOT EXISTS notify_group_ok AFTER UPDATE OF accepted ON group_members
    WHEN NEW.accepted AND NOT OLD.accepted BEGIN
        DELETE FROM notifications WHERE kind = 'group_request' AND group_id = NEW.group_id AND actor_id = NEW.user_id;
        INSERT INTO notifications (user_id, actor_id, kind, group_id)
        SELECT users.id, user_groups.owner_id, 'group_ok', NEW.group_id
        FROM user_groups JOIN users ON users.id = NEW.user_id
        WHERE user_groups.id = NEW.group_id AND NOT users.is_bot;
    END;
    CREATE TRIGGER IF NOT EXISTS forget_group_request AFTER DELETE ON group_members BEGIN
        DELETE FROM notifications WHERE group_id = OLD.group_id
            AND (kind = 'group_request' AND actor_id = OLD.user_id OR kind = 'group_ok' AND user_id = OLD.user_id);
    END;
"""
router = APIRouter(prefix="/api/groups")


def require_group(conn, group_id, user_id, member=False):
    """Gruppen, om du får se vad som står i den. member = du måste vara med."""
    group = require_row(conn, "user_groups", group_id, "Gruppen finns inte")
    if (group["private"] or member) and not is_member(conn, group_id, user_id):
        raise HTTPException(403, "Bara för medlemmar i gruppen")
    return group


def require_own_group(conn, group_id, user_id):
    group = require_row(conn, "user_groups", group_id, "Gruppen finns inte")
    if group["owner_id"] != user_id:
        raise HTTPException(403, "Bara den som startat gruppen kan göra det")
    return group


def groups_to_dicts(conn, user_id, where="", values=()):
    """Grupperna, de med flest medlemmar först."""
    rows = conn.execute(f"""
        SELECT g.*, mine.accepted AS mine,
               (SELECT COUNT(*) FROM group_members WHERE group_id = g.id AND accepted) AS members,
               (SELECT COUNT(*) FROM group_members WHERE group_id = g.id AND NOT accepted) AS asking
        FROM user_groups g LEFT JOIN group_members mine ON mine.group_id = g.id AND mine.user_id = ?
        {where} ORDER BY members DESC, g.name
    """, (user_id, *values)).fetchall()
    return [{
        "id": row["id"],
        "name": row["name"],
        "icon": row["icon"],
        "description": row["description"],
        "private": bool(row["private"]),
        "political": bool(row["political"]),
        "members": row["members"],
        "is_owner": row["owner_id"] == user_id,
        "status": {None: "none", 0: "asked", 1: "member"}[row["mine"]],
        "asking": row["asking"] if row["owner_id"] == user_id else 0,
    } for row in rows]


def people_in(conn, group_id, accepted):
    return [public_user(row) for row in conn.execute(
        "SELECT users.id, users.username, users.name, users.avatar FROM group_members m "
        "JOIN users ON users.id = m.user_id JOIN user_groups g ON g.id = m.group_id "
        "WHERE m.group_id = ? AND m.accepted = ? ORDER BY m.user_id = g.owner_id DESC, m.created_at, users.name LIMIT 200",
        (group_id, accepted))]


def group_page(conn, group_id, user_id):
    groups = groups_to_dicts(conn, user_id, "WHERE g.id = ?", (group_id,))
    if not groups:
        raise HTTPException(404, "Gruppen finns inte")
    group = groups[0]
    group["can_see"] = not group["private"] or group["status"] == "member"
    group["people"] = people_in(conn, group_id, 1) if group["can_see"] else []
    group["requests"] = people_in(conn, group_id, 0) if group["is_owner"] else []
    group["owner"] = public_user(conn.execute(
        "SELECT users.* FROM users JOIN user_groups ON owner_id = users.id WHERE user_groups.id = ?", (group_id,)).fetchone())
    return group


class Group(BaseModel):
    name: str
    description: str = ""
    icon: str = "👥"
    private: bool = False
    political: bool = False

    def clean(self, conn, group_id=0):
        name = " ".join(clean_text(self.name, MAX_NAME, "Namnet").split())
        if not name:
            raise HTTPException(400, "Skriv ett namn på gruppen")
        # Jämförs i Python, för SQLite ser inte att "Ö" och "ö" är samma bokstav
        if any(row["name"].lower() == name.lower() for row in
               conn.execute("SELECT name FROM user_groups WHERE id != ?", (group_id,))):
            raise HTTPException(400, "Det finns redan en grupp som heter så")
        return (name, clean_text(self.description, MAX_DESCRIPTION, "Beskrivningen"),
                clean_text(self.icon, 10, "Symbolen") or "👥", self.private, self.political)


@router.get("")
def list_groups(user=Depends(current_user)):
    with db() as conn:
        return groups_to_dicts(conn, user["id"])


@router.post("", status_code=201)
def create_group(data: Group, user=Depends(current_user)):
    with db() as conn:
        group_id = conn.execute("INSERT INTO user_groups (name, description, icon, private, political, owner_id) "
                                "VALUES (?, ?, ?, ?, ?, ?)", (*data.clean(conn), user["id"])).lastrowid
        conn.execute("INSERT INTO group_members (group_id, user_id) VALUES (?, ?)", (group_id, user["id"]))
        bot_groups.on_created(conn, require_group(conn, group_id, user["id"]), memory.circle(user["id"]))
        result = group_page(conn, group_id, user["id"])
    memory.sync_groups(user["id"])
    return result


@router.get("/{group_id}")
def get_group(group_id: int, user=Depends(current_user)):
    with db() as conn:
        return group_page(conn, group_id, user["id"])


@router.put("/{group_id}")
def edit_group(group_id: int, data: Group, user=Depends(current_user)):
    with db() as conn:
        require_own_group(conn, group_id, user["id"])
        conn.execute("UPDATE user_groups SET name = ?, description = ?, icon = ?, private = ?, political = ? "
                     "WHERE id = ?", (*data.clean(conn, group_id), group_id))
        waiting = []
        if not data.private:  # i en öppen grupp behöver ingen vänta
            waiting = [row["user_id"] for row in conn.execute(
                "SELECT user_id FROM group_members WHERE group_id = ? AND NOT accepted", (group_id,)).fetchall()]
            conn.execute("UPDATE group_members SET accepted = 1 WHERE group_id = ? AND NOT accepted", (group_id,))
        result = group_page(conn, group_id, user["id"])
    for user_id in waiting:
        memory.sync_groups(user_id)
    return result


@router.delete("/{group_id}")
def delete_group(group_id: int, user=Depends(current_user)):
    with db() as conn:
        require_own_group(conn, group_id, user["id"])
        images = conn.execute("""
            SELECT image FROM posts WHERE group_id = :id
            UNION ALL SELECT c.image FROM comments c JOIN posts ON posts.id = c.post_id WHERE group_id = :id
            UNION ALL SELECT a.image FROM additions a JOIN posts ON posts.id = a.post_id WHERE group_id = :id
        """, {"id": group_id}).fetchall()
        conn.execute("DELETE FROM user_groups WHERE id = ?", (group_id,))  # inlägg och medlemmar följer med
    memory.remove_group(group_id)
    delete_images(images)
    return {"ok": True}


@router.post("/{group_id}/join")
def join_group(group_id: int, user=Depends(current_user)):
    """Går med direkt i en öppen grupp, frågar i en privat."""
    with db() as conn:
        group = require_row(conn, "user_groups", group_id, "Gruppen finns inte")
        new = conn.execute("INSERT OR IGNORE INTO group_members (group_id, user_id, accepted) VALUES (?, ?, ?)",
                           (group_id, user["id"], not group["private"])).rowcount
        if new and group["private"]:
            bot_groups.on_asked(conn, group, user["id"])
        result = group_page(conn, group_id, user["id"])
    memory.sync_groups(user["id"])
    return result


@router.delete("/{group_id}/join")
def leave_group(group_id: int, user=Depends(current_user)):
    """Lämnar gruppen, eller ångrar sin förfrågan."""
    with db() as conn:
        group = require_row(conn, "user_groups", group_id, "Gruppen finns inte")
        if group["owner_id"] == user["id"]:
            raise HTTPException(400, "Du har startat gruppen. Ta bort den i stället.")
        conn.execute("DELETE FROM group_members WHERE group_id = ? AND user_id = ?", (group_id, user["id"]))
        result = group_page(conn, group_id, user["id"])
    memory.sync_groups(user["id"])
    return result


@router.post("/{group_id}/members/{username}")
def accept_member(group_id: int, username: str, user=Depends(current_user)):
    with db() as conn:
        require_own_group(conn, group_id, user["id"])
        other = user_by_name(conn, username)
        if not conn.execute("UPDATE group_members SET accepted = 1 WHERE group_id = ? AND user_id = ?",
                            (group_id, other["id"])).rowcount:
            raise HTTPException(404, "Förfrågan finns inte längre")
        result = group_page(conn, group_id, user["id"])
    memory.sync_groups(other["id"])
    return result


@router.delete("/{group_id}/members/{username}")
def remove_member(group_id: int, username: str, user=Depends(current_user)):
    """Tar bort en medlem, eller säger nej till en förfrågan."""
    with db() as conn:
        require_own_group(conn, group_id, user["id"])
        other = user_by_name(conn, username)
        if other["id"] == user["id"]:
            raise HTTPException(400, "Du kan inte ta bort dig själv")
        conn.execute("DELETE FROM group_members WHERE group_id = ? AND user_id = ?", (group_id, other["id"]))
        result = group_page(conn, group_id, user["id"])
    memory.sync_groups(other["id"])
    return result
