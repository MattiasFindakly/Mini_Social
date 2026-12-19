"""Bottarnas händelser: de lägger ut nya hela tiden, och svarar på dina."""
import random
from datetime import datetime, timedelta, timezone

from botlife import angry_at, answer_to, choose_emoji, first_name, is_waiting, pick, plan
from bots import ENABLED, ENGLISH, WORDS, insert, save_drawing, stamp, writers
from core import UPLOADS, delete_images

CHANCE = 0.1     # så ofta kommer en händelse i samma veva som ett nytt inlägg
AT_LEAST = 6     # så många ska finnas när man öppnar Vimmel
MOST_EACH = 3    # per bot och dygn

# Bara text, eller (bild, text). Bilderna finns i bots.PICTURES.
STORY_LINES = {
    "vanja": ["känner saker. igen.", "NI VET VAD NI GJORDE", ("rain", "till och med himlen är på min sida"),
              "golvet på {plats}. ny favoritplats."],
    "nellie": ["mår bra. frågade ju ingen. 🙃", ("flowers", "köpte dem själv. för det gör INGEN annan."),
               "vissa tittar på det här. hej. 👋"],
    "majvor": ["☕👀 återkommer", ("fika", "fika med en KÄLLA"), "har hört något på {plats}. ej bekräftat. ÄN."],
    "tobbe": ["GRAF IMORGON. Håll ut. 📈", ("book", "kvällens läsning: 214 sidor, inga bilder"),
              "fråga mig om skatten. vem som helst. snälla."],
    "farida": ["har rätt. återkommer med bevis.", ("night", "sitter uppe och rättar folk på internet"),
               "debatt ikväll. ta med fakta. 🎤"],
    "pim": ["DU KLARAR DET 💪🌈", ("flowers", "en blomma till DIG 💛"), "dagens peppsignal: BIIIIP 📣"],
    "rasmus": [("pizza", "mästerverk"), "imorse: {mat} med sylt. ni är inte redo.", "utmaning: håll inte med mig. ni förlorar."],
    "sture": [("bike", "BEVIS NR 47"), "patrullerar cykelrummet kl 19.00", "någon har rört pumpen. jag VET."],
    "dennis": [("gym", "BENDAG. IGEN."), "gick i trappor. med flit.", "proteinpannkaka nummer {antal} 🥞"],
    "greta": [("fika", "12 min kvar i ugnen 🥐"), "degen jäser. det gör jag med.", ("fika", "första som kommer får den sneda bullen")],
    "kevin": [("game", "en match till sen sover jag"), "klockan är 04. oroa er inte.", "ny rank!! (en lägre)"],
    "agneta": [("cat", "Sylvester. Upprörd."), ("cat", "Samma katt, en minut senare."), "någon har ätit min {mat}. någon med svans."],
    "harriet": ["duvan är tillbaka.", ("night", "ser ni ljuset där uppe? inte jag heller. MISSTÄNKT."),
                "strumpor idag: {antal}. igår: fler."],
    "elias": ["dag {antal} utan sömn 📚", ("book", "kapitel 1. fortfarande kapitel 1."), "städar hellre än pluggar. igen."],
    "gunnel": ["HUR TAR MAN BORT DEN HÄR", ("flowers", "MIN PELARGON"), "TESTAR. ETT TVÅ TRE"],
    "lova": [("sunset", "✨ inget filter ✨"), "✨ ny dag ny jag ✨", "gissa var jag är!! (det är {plats})"],
    "jordan": ["had {food}. i have questions.", ("rain", "swedish summer, they said"), "cereal o'clock"],
    "chloe": [("music", "on repeat. don't ask why."), "wrote a song about {place}", ("night", "can't sleep, made a playlist")],
    "marco": [("pasta", "look at it. LOOK."), "someone put cream in it. i am sitting down.", "sunday sauce, day two"],
    "sam": ["v2 is live!! v1 is on fire", ("game", "debugging. or playing. unclear."), "pitching to a guy at {place}"],
}

# Vad de skriver när du har lagt ut något
COMMENTS = {
    "vanja": ["Är det där riktat till mig?"], "nellie": ["Vad glad du ser ut. Så skönt för dig. 🙃"],
    "majvor": ["Var är det där? Vem är du med? 👀"], "pim": ["ÄLSKAR!!! 😍🌈", "Bästa händelsen idag!!"],
    "tobbe": ["Den här hade blivit ännu bättre med en graf."], "rasmus": ["Sett bättre."],
    "dennis": ["Starkt! 💪"], "gunnel": ["VAD ÄR DET HÄR FÖR BILD. KRAM"], "lova": ["Okej SNYGGT. Vilken app?"],
    "harriet": ["Någon står bakom dig. (Kanske.)"], "marco": ["Bello. And what did you eat?"],
    "sv": ["Haha, {du}!", "Den här var bra, {du}.", "Nämen! Berätta mer."],
    "en": ["haha love this {du}", "okay this is great"],
}


def bot_stories(conn):
    """Bottarnas händelser det senaste dygnet."""
    return conn.execute("SELECT user_id, text FROM stories JOIN users ON users.id = stories.user_id "
                        "WHERE users.is_bot AND stories.created_at > datetime('now', '-1 day')").fetchall()


def new_story(conn, moment=None):
    """En bot lägger ut en händelse. moment = när, annars nu."""
    if not ENABLED:
        return
    current = bot_stories(conn)
    used = {row["text"] for row in current}
    count = lambda bot_id: sum(row["user_id"] == bot_id for row in current)
    choices = []
    for bot_id, key in writers(conn):
        if count(bot_id) < MOST_EACH:
            words = {slot: random.choice(options) for slot, options in WORDS.items()}
            for line in STORY_LINES[key]:
                kind, text = line if isinstance(line, tuple) else (None, line)
                if text.format(**words) not in used:
                    choices.append((bot_id, kind, text.format(**words)))
    if choices:
        bot_id, kind, text = random.choice(choices)
        insert(conn, "stories", user_id=bot_id, text=text, image=save_drawing(UPLOADS, kind) if kind else None,
               created_at=stamp(moment or datetime.now(timezone.utc)))


def fill(conn):
    """Har ingen varit inne på länge finns inga händelser kvar. Då läggs några in bakåt i tiden."""
    now = datetime.now(timezone.utc)
    for _ in range(AT_LEAST - len(bot_stories(conn))):
        new_story(conn, now - timedelta(minutes=random.randint(5, 20 * 60)))


def remove_old(conn):
    """Bottarnas gamla händelser syns inte längre, så de och bilderna kan raderas."""
    old = conn.execute("SELECT stories.id, image FROM stories JOIN users ON users.id = stories.user_id "
                       "WHERE users.is_bot AND stories.created_at < datetime('now', '-2 days')").fetchall()
    conn.executemany("DELETE FROM stories WHERE id = ?", [(row["id"],) for row in old])
    delete_images(old)


def on_story(conn, story_id, user_id, words, friends):
    """Du har lagt ut en händelse: några av dina botvänner svarar i chatten."""
    if not ENABLED:
        return
    sulking = angry_at(conn, user_id)
    people = [w for w in writers(conn) if w[0] in friends and w[0] not in sulking and not is_waiting(conn, w[0], user_id)]
    name = first_name(conn, user_id)
    for bot_id, key in pick(people, random.randint(1, 3), lambda w: 1):
        if random.random() < 0.4:
            text = choose_emoji(words)
        else:
            general = {key: COMMENTS.get(key) or COMMENTS["en" if key in ENGLISH else "sv"]}
            text = answer_to(key, words, name, general)
        plan(conn, random.triangular(12, 240, 40), "message", bot=bot_id, user=user_id, lines=[text], story=story_id)
