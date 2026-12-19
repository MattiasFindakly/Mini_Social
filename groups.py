"""Grupper av tre sorter:
  open     alla kan läsa och gå med
  ask      alla kan läsa, men man måste bli insläppt eller inbjuden
  private  syns bara för medlemmar och inbjudna, och man kommer in med en inbjudan
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

import bot_groups
from core import (clean_text, current_user, db, delete_images, friend_status, friends_of, is_member, public_user,
                  require_row, user_by_name)
from memory import memory

KINDS = ["open", "ask", "private"]
MAX_NAME = 40
MAX_DESCRIPTION = 300

GROUP_SQL = """
    CREATE TABLE IF NOT EXISTS user_groups (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL COLLATE NOCASE UNIQUE,
        icon TEXT NOT NULL DEFAULT '👥',
        description TEXT NOT NULL DEFAULT '',
        private INTEGER NOT NULL DEFAULT 0,  -- bara med inbjudan
        ask INTEGER NOT NULL DEFAULT 0,      -- man måste fråga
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
    CREATE TABLE IF NOT EXISTS group_invites (
        group_id INTEGER NOT NULL REFERENCES user_groups(id) ON DELETE CASCADE,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        by_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        declined INTEGER NOT NULL DEFAULT 0,  -- 1 = tackat nej eller lämnat, så att bottarna inte tjatar
        PRIMARY KEY (group_id, user_id)
    );
    CREATE INDEX IF NOT EXISTS group_invites_user ON group_invites(user_id);
"""
# Körs när kolumnerna posts.group_id och notifications.group_id finns
GROUP_TRIGGERS = """
    CREATE INDEX IF NOT EXISTS posts_group ON posts(group_id, created_at, id);
    -- Någon vill gå med i din grupp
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
    -- Någon bjuder in dig
    CREATE TRIGGER IF NOT EXISTS notify_group_invite AFTER INSERT ON group_invites WHEN NOT NEW.declined BEGIN
        INSERT INTO notifications (user_id, actor_id, kind, group_id)
        SELECT id, NEW.by_id, 'group_invite', NEW.group_id FROM users WHERE id = NEW.user_id AND NOT is_bot;
    END;
    CREATE TRIGGER IF NOT EXISTS forget_group_invite AFTER DELETE ON group_invites BEGIN
        DELETE FROM notifications WHERE kind = 'group_invite' AND group_id = OLD.group_id AND user_id = OLD.user_id;
    END;
    -- Den du bjöd in har gått med
    CREATE TRIGGER IF NOT EXISTS notify_group_joined AFTER INSERT ON group_members WHEN NEW.accepted BEGIN
        INSERT INTO notifications (user_id, actor_id, kind, group_id)
        SELECT users.id, NEW.user_id, 'group_joined', NEW.group_id
        FROM group_invites i JOIN users ON users.id = i.by_id
        WHERE i.group_id = NEW.group_id AND i.user_id = NEW.user_id AND NOT i.declined AND NOT users.is_bot;
        DELETE FROM group_invites WHERE group_id = NEW.group_id AND user_id = NEW.user_id;
    END;
    CREATE TRIGGER IF NOT EXISTS use_group_invite AFTER UPDATE OF accepted ON group_members WHEN NEW.accepted BEGIN
        DELETE FROM group_invites WHERE group_id = NEW.group_id AND user_id = NEW.user_id;
    END;
"""
router = APIRouter(prefix="/api/groups")


def is_invited(conn, group_id, user_id):
    return conn.execute("SELECT 1 FROM group_invites WHERE group_id = ? AND user_id = ? AND NOT declined",
                        (group_id, user_id)).fetchone() is not None


def find_group(conn, group_id, user_id):
    """Gruppen, om du får veta att den finns."""
    group = require_row(conn, "user_groups", group_id, "Gruppen finns inte")
    if group["private"] and not is_member(conn, group_id, user_id) and not is_invited(conn, group_id, user_id):
        raise HTTPException(404, "Gruppen finns inte")
    return group


def require_group(conn, group_id, user_id, member=False):
    """Gruppen, om du får se vad som står i den. member = du måste vara med."""
    group = find_group(conn, group_id, user_id)
    if (group["private"] or member) and not is_member(conn, group_id, user_id):
        raise HTTPException(403, "Bara för medlemmar i gruppen")
    return group


def require_own_group(conn, group_id, user_id):
    group = find_group(conn, group_id, user_id)
    if group["owner_id"] != user_id:
        raise HTTPException(403, "Bara den som startat gruppen kan göra det")
    return group


def groups_to_dicts(conn, user_id, group_id=None):
    """Grupperna du kan se (eller bara en av dem), de med flest medlemmar först."""
    rows = conn.execute(f"""
        SELECT g.*, mine.accepted AS mine, inviter.name AS inviter,
               (SELECT COUNT(*) FROM group_members WHERE group_id = g.id AND accepted) AS members,
               (SELECT COUNT(*) FROM group_members WHERE group_id = g.id AND NOT accepted) AS asking
        FROM user_groups g
        LEFT JOIN group_members mine ON mine.group_id = g.id AND mine.user_id = :me
        LEFT JOIN group_invites i ON i.group_id = g.id AND i.user_id = :me AND NOT i.declined
        LEFT JOIN users inviter ON inviter.id = i.by_id
        WHERE (NOT g.private OR mine.accepted OR inviter.id) {"AND g.id = :group" if group_id else ""}
        ORDER BY members DESC, g.name
    """, {"me": user_id, "group": group_id}).fetchall()
    return [{
        "id": row["id"],
        "name": row["name"],
        "icon": row["icon"],
        "description": row["description"],
        "kind": "private" if row["private"] else "ask" if row["ask"] else "open",
        "members": row["members"],
        "is_owner": row["owner_id"] == user_id,
        "status": "member" if row["mine"] else "invited" if row["inviter"] else "asked" if row["mine"] == 0 else "none",
        "invited_by": None if row["mine"] else row["inviter"],
        "asking": row["asking"] if row["owner_id"] == user_id else 0,
    } for row in rows]


def people_in(conn, group_id, accepted):
    return [public_user(row) for row in conn.execute(
        "SELECT users.id, users.username, users.name, users.avatar FROM group_members m "
        "JOIN users ON users.id = m.user_id JOIN user_groups g ON g.id = m.group_id "
        "WHERE m.group_id = ? AND m.accepted = ? ORDER BY m.user_id = g.owner_id DESC, m.created_at, users.name LIMIT 200",
        (group_id, accepted))]


def group_page(conn, group_id, user_id):
    groups = groups_to_dicts(conn, user_id, group_id)
    if not groups:
        raise HTTPException(404, "Gruppen finns inte")
    group = groups[0]
    group["can_see"] = group["kind"] != "private" or group["status"] == "member"
    group["people"] = people_in(conn, group_id, 1) if group["can_see"] else []
    group["requests"] = people_in(conn, group_id, 0) if group["is_owner"] else []
    group["owner"] = public_user(conn.execute(
        "SELECT users.* FROM users JOIN user_groups ON owner_id = users.id WHERE user_groups.id = ?", (group_id,)).fetchone())
    return group


class Group(BaseModel):
    name: str
    description: str = ""
    icon: str = "👥"
    kind: str = "open"

    def clean(self, conn, group_id=0):
        name = " ".join(clean_text(self.name, MAX_NAME, "Namnet").split())
        if not name:
            raise HTTPException(400, "Skriv ett namn på gruppen")
        # Jämförs i Python, för SQLite ser inte att "Ö" och "ö" är samma bokstav
        if any(row["name"].lower() == name.lower() for row in
               conn.execute("SELECT name FROM user_groups WHERE id != ?", (group_id,))):
            raise HTTPException(400, "Det finns redan en grupp som heter så")
        if self.kind not in KINDS:
            raise HTTPException(400, "Okänd sorts grupp")
        return (name, clean_text(self.description, MAX_DESCRIPTION, "Beskrivningen"),
                clean_text(self.icon, 10, "Symbolen") or "👥", self.kind == "private", self.kind == "ask")


@router.get("")
def list_groups(user=Depends(current_user)):
    with db() as conn:
        return groups_to_dicts(conn, user["id"])


@router.post("", status_code=201)
def create_group(data: Group, user=Depends(current_user)):
    with db() as conn:
        group_id = conn.execute("INSERT INTO user_groups (name, description, icon, private, ask, owner_id) "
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
        conn.execute("UPDATE user_groups SET name = ?, description = ?, icon = ?, private = ?, ask = ? "
                     "WHERE id = ?", (*data.clean(conn, group_id), group_id))
        waiting = []
        if data.kind == "private":  # dit kommer man bara med en inbjudan
            conn.execute("DELETE FROM group_members WHERE group_id = ? AND NOT accepted", (group_id,))
        if data.kind == "open":  # här behöver ingen vänta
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
    """Går med direkt om gruppen är öppen eller om man är inbjuden. Annars blir det en fråga."""
    with db() as conn:
        group = find_group(conn, group_id, user["id"])
        welcome = not group["ask"] or is_invited(conn, group_id, user["id"])
        new = conn.execute("INSERT OR IGNORE INTO group_members (group_id, user_id, accepted) VALUES (?, ?, ?)",
                           (group_id, user["id"], welcome)).rowcount
        if welcome:  # hade man redan frågat så är man inne nu
            conn.execute("UPDATE group_members SET accepted = 1 WHERE group_id = ? AND user_id = ? AND NOT accepted",
                         (group_id, user["id"]))
        elif new:
            bot_groups.on_asked(conn, group, user["id"])
        result = group_page(conn, group_id, user["id"])
    memory.sync_groups(user["id"])
    return result


@router.delete("/{group_id}/join")
def leave_group(group_id: int, user=Depends(current_user)):
    """Lämnar gruppen, ångrar sin förfrågan eller tackar nej till en inbjudan."""
    with db() as conn:
        group = find_group(conn, group_id, user["id"])
        if group["owner_id"] == user["id"]:
            raise HTTPException(400, "Du har startat gruppen. Ta bort den i stället.")
        conn.execute("DELETE FROM group_members WHERE group_id = ? AND user_id = ?", (group_id, user["id"]))
        conn.execute("DELETE FROM group_invites WHERE group_id = ? AND user_id = ?", (group_id, user["id"]))
        conn.execute("INSERT INTO group_invites (group_id, user_id, by_id, declined) VALUES (?, ?, ?, 1)",
                     (group_id, user["id"], user["id"]))
        # En privat grupp finns inte längre för den som gått
        result = None if group["private"] else group_page(conn, group_id, user["id"])
    memory.sync_groups(user["id"])
    return result


@router.get("/{group_id}/friends")
def friends_to_invite(group_id: int, user=Depends(current_user)):
    """Dina vänner som inte är med än, och om de redan är inbjudna."""
    with db() as conn:
        require_group(conn, group_id, user["id"], member=True)
        members = {row["user_id"] for row in conn.execute(
            "SELECT user_id FROM group_members WHERE group_id = ? AND accepted", (group_id,))}
        return [{**public_user(friend), "invited": is_invited(conn, group_id, friend["id"])}
                for friend in friends_of(conn, user["id"]) if friend["id"] not in members]


@router.post("/{group_id}/invites/{username}")
def invite(group_id: int, username: str, user=Depends(current_user)):
    """Alla medlemmar får bjuda in sina vänner."""
    with db() as conn:
        require_group(conn, group_id, user["id"], member=True)
        other = user_by_name(conn, username)
        if friend_status(conn, user["id"], other["id"]) != "friends":
            raise HTTPException(403, "Du kan bara bjuda in dina vänner")
        if is_member(conn, group_id, other["id"]):
            raise HTTPException(400, f"{other['name']} är redan med")
        if not is_invited(conn, group_id, other["id"]):
            add_invite(conn, group_id, other["id"], user["id"])
            if other["is_bot"]:
                bot_groups.on_invited(conn, group_id, other["id"])
    return {"invited": True}


def add_invite(conn, group_id, user_id, by_id):
    conn.execute("DELETE FROM group_invites WHERE group_id = ? AND user_id = ?", (group_id, user_id))  # ett gammalt nej
    conn.execute("INSERT INTO group_invites (group_id, user_id, by_id) VALUES (?, ?, ?)", (group_id, user_id, by_id))


@router.delete("/{group_id}/invites/{username}")
def take_back_invite(group_id: int, username: str, user=Depends(current_user)):
    """Den som bjöd in, eller den som startat gruppen, kan ångra en inbjudan."""
    with db() as conn:
        group = require_group(conn, group_id, user["id"], member=True)
        conn.execute("DELETE FROM group_invites WHERE group_id = ? AND user_id = ? AND NOT declined AND ? IN (by_id, ?)",
                     (group_id, user_by_name(conn, username)["id"], user["id"], group["owner_id"]))
    return {"invited": False}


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
