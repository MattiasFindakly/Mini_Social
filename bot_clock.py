"""Bottarnas klocka: hur fort det händer saker, och vad som är dags att göra."""
import os
import random
import threading
import time

import bot_groups
import bot_polls
import bot_stories
import botlife
from core import db
from memory import memory

TEMPOS = {"paus": 0, "lugnt": 120, "lagom": 40, "livligt": 12}  # sekunder mellan nya inlägg
LIVE_SCALE = float(os.environ.get("VIMMEL_LIVE", "1"))  # för tester: 0 = inget nytt, 0.1 = tio gånger fortare
tick_lock = threading.Lock()
last_bot_post = 0.0
last_bot_tick = None
data_version = None  # ändras av testdata.py


def get_tempo(conn):
    row = conn.execute("SELECT value FROM settings WHERE key = 'tempo'").fetchone()
    return row["value"] if row else "lagom"


def speed(conn):
    """Hur fort bottarnas klocka går: 1 på lagom, fortare på livligt, 0 på paus."""
    seconds = TEMPOS[get_tempo(conn)] * LIVE_SCALE
    return TEMPOS["lagom"] / seconds if seconds else 0


def run_bot_plans():
    """Gör det bottarna har planerat och som är dags: reaktioner, svar, vänskaper."""
    global last_bot_tick, data_version
    with tick_lock:
        now = time.monotonic()
        passed = now - (last_bot_tick or now)
        last_bot_tick = now
        with db() as conn:
            version = conn.execute("SELECT value FROM settings WHERE key = 'data_version'").fetchone()
            rate = speed(conn)
            pairs = botlife.run_plans(conn, passed * rate) if rate else []
        if version and version["value"] != data_version:
            data_version = version["value"]
            memory.load()
        for a, b in pairs:
            if a == "group":
                memory.sync_groups(b)
            else:
                memory.sync_friends(a, b)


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
            friends = memory.circle(viewer["id"])
            new = bot_polls.new_poll(conn, friends, viewer) if bot_polls.is_time(conn) else None
            new = new or botlife.new_post(conn, friends, viewer)
            if random.random() < bot_stories.CHANCE:
                bot_stories.remove_old(conn)
                bot_stories.new_story(conn)
            if random.random() < bot_groups.INVITE:
                bot_groups.invite_viewer(conn, friends, viewer)
            extra = bot_groups.new_post(conn, friends, viewer) if random.random() < bot_groups.CHANCE else None
        if extra:
            memory.add_post(*extra)
        if new:
            last_bot_post = time.monotonic()
            memory.add_post(*new)
