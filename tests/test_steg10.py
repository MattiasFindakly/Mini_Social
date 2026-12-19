"""Bottarna lever: de reagerar och svarar, tar ställning till vänförfrågningar, skvallrar, bråkar och blir sams."""
import json
import os
import random
import re
import sys
from collections import Counter

from playwright.sync_api import expect, sync_playwright

from common import PROJECT, SHOTS, URL, check, temp_folder, vimmel

# ---------- Reglerna, utan webbläsare ----------

tmp = temp_folder()
os.environ.update(VIMMEL_DB=str(tmp / "regler.db"), VIMMEL_UPLOADS=str(tmp / "uploads"), VIMMEL_BOTS="1",
                  VIMMEL_LIVE="1", VIMMEL_DRAMA="0")
sys.path.insert(0, str(PROJECT))
import botlife as life  # noqa: E402
import bots  # noqa: E402
import main as m  # noqa: E402

random.seed(10)
keys = [key for key, *_ in bots.BOTS]


def query(sql, *values):
    with m.db() as conn:
        return [tuple(row) for row in conn.execute(sql, values)]


def one(sql, *values):
    return query(sql, *values)[0][0]


def run(seconds=0, rounds=1):
    """Låter tiden gå. Många varv med 0 sekunder betar av det som är dags."""
    for i in range(rounds):
        with m.db() as conn:
            pairs = life.run_plans(conn, seconds)
        for pair in pairs:
            m.memory.sync_friends(*pair)


def run_all():
    for _ in range(200):
        if not one("SELECT COUNT(*) FROM bot_plans WHERE kind != 'scene'"):
            return
        run(60)
    raise AssertionError("planerna tar aldrig slut")


def clear():
    with m.db() as conn:
        conn.execute("DELETE FROM bot_plans")


def forget():
    """Ändrar gamla botinlägg, för samma text skrivs inte igen förrän den har sjunkit undan."""
    with m.db() as conn:
        conn.execute("UPDATE posts SET text = text || ' ' || id WHERE user_id IN (SELECT id FROM users WHERE is_bot)")


def next_post(starter=None):
    """Ett nytt botinlägg. starter = feud, gossip eller sulk, annars ett vanligt eller det som väntar."""
    with m.db() as conn:
        new = (starter or life.new_post)(conn, m.memory.circle(bo["id"]), bo)
    if new:
        m.memory.add_post(*new)
    return new


def post(text):
    return m.create_post(text=text, image=None, extend="none", user=bo)["id"]


def comment(post_id, text, parent=None):
    return m.create_comment(post_id, text=text, parent_id=parent, image=None, user=bo)["id"]


def befriend(key):
    with m.db() as conn:
        life.do_befriend(conn, ids[key], bo["id"])
    m.memory.sync_friends(ids[key], bo["id"])


def status(key):
    with m.db() as conn:
        return m.friend_status(conn, bo["id"], ids[key])


m.init_db()
with m.db() as conn:
    conn.execute("INSERT INTO users (username, name, password_hash) VALUES ('bobo', 'Bo {Berg}', 'x')")
    bots.create(conn, m.UPLOADS, m.hasher)
    ids = {key: bot_id for bot_id, key in life.writers(conn)}
m.memory.load()
bo = {"id": one("SELECT id FROM users WHERE username = 'bobo'"), "username": "bobo", "name": "Bo {Berg}"}
name_of = dict(query("SELECT id, name FROM users"))

# Alla mallar går att fylla i, och namnen i dem finns
slots = {slot: options[0] for slot, options in bots.WORDS.items()}
for group in [*[lines for _, lines in life.TOPICS.values()], life.DIRECT, life.SULKY, life.BUTT_IN, life.COMEBACK,
              life.ANGRY, life.IGNORED, life.SORRY, life.DUMPED]:
    assert set(group) <= {*keys, "sv", "en"}, group
    for options in group.values():
        for line in options:
            assert "{" not in line.format(du="Bo", den="Pim"), line
for group in life.GOSSIP.values():
    assert all(line.format(du="Bo", den="Pim", citat="x", antal=3) for line in group)
for a, b, text, *lines in life.FIGHTS + life.MAKEUPS:
    assert {a, b, *(who for who, _ in lines)} <= set(keys) and "{" not in text.format(**slots), text
assert all("{" not in line.format(a="A", b="B") for line in life.BROKEN + life.HEALED)
assert set(life.DIRECT) == set(keys) and {key for key in keys} >= {*life.QUICK, *life.SLOW, *life.NO_CHANCE}
assert set(life.ANGRY) == set(life.IGNORED) == set(life.SORRY) == set(life.SULKERS)
pairs = lambda scripts: {frozenset(script[:2]) for script in scripts}
check(pairs(life.FIGHTS) == pairs(life.MAKEUPS), "alla mallar går att fylla i, och alla som bråkar kan bli sams")

words = {"Jag är så trött": "ledsen", "Hata skatten": "pengar", "Vill ha PIZZA!": "mat", "Min katt sover": "djur",
         "Hej på er": "hej", "Vad ska jag göra?": "fråga", "fan vad dumt": "arg",
         "Hejdå": "hejdå", "Hur mår du?": "mår"}
for text, topic in words.items():
    assert life.TOPICS[topic][1] in life.find_topics(text), (text, topic)
for text in ["Det var fantastiskt", "Hundra gymnasister", "Catch the moment", "Hejdlöst kul", "Tack för mig."]:
    assert not life.find_topics(text), text
check(True, "de känner igen ord, men inte mitt inne i andra ord")

# Dina inlägg
for key in ["pim", "majvor", "tobbe", "greta", "vanja"]:
    befriend(key)
friend_ids = {ids[key] for key in ["pim", "majvor", "tobbe", "greta", "vanja"]}
reactions, tops, by_friends = [], [], 0
for i in range(40):
    clear()
    post_id = post(f"Min katt åt min pizza, dag {i}")
    waits = sorted(w for (w,) in query("SELECT wait FROM bot_plans"))
    assert 3 <= waits[0] <= 8 and waits[-1] <= 240, waits
    assert one("SELECT COUNT(*) FROM post_reactions WHERE post_id = ?", post_id) == 0
    run_all()
    reactors = query("SELECT user_id FROM post_reactions WHERE post_id = ?", post_id)
    reactions.append(len(reactors))
    by_friends += sum(user_id in friend_ids for (user_id,) in reactors)
    texts = query("SELECT text, parent_id FROM comments WHERE post_id = ?", post_id)
    tops.append(sum(parent is None for _, parent in texts))
    assert len({text for text, parent in texts if parent is None}) == tops[-1], texts
    assert not any("{du}" in text or "{den}" in text for text, _ in texts), texts
check(min(reactions) >= 5 and max(reactions) <= 12 and len(set(reactions)) > 3, f"5–12 reaktioner ({sorted(set(reactions))})")
check(min(tops) >= 2 and max(tops) <= 5, f"2–5 kommentarer, aldrig samma två gånger ({sorted(set(tops))})")
share = by_friends / sum(reactions)
check(share > 0.35, f"mest från vännerna: 5 av 20 bottar står för {share:.0%}")
said = Counter(text for (text,) in query("SELECT c.text FROM comments c JOIN posts p ON p.id = c.post_id WHERE p.user_id = ?", bo["id"]))
check(any("ananas" in text.lower() for text in said) and any("DJUR" in text for text in said), "de pratar om det du skrev")

clear()
post_id = post("Tas strax bort")
comment(post_id, "Hej själv")
m.delete_post(post_id, user=bo)
run_all()
check(one("SELECT COUNT(*) FROM comments WHERE post_id = ?", post_id) == 0, "ett borttaget inlägg får inga kommentarer, och inget går sönder")

# Svar i tråden
answers = others = 0
for i in range(60):
    clear()
    post_id = one("SELECT MAX(id) FROM posts WHERE user_id = ?", ids["tobbe"])
    mine = comment(post_id, f"Skatten är för hög, säger jag {i}")
    run_all()
    thread = query("SELECT user_id, text FROM comments WHERE parent_id = ? ORDER BY id", mine)
    answers += bool(thread) and thread[0][0] == ids["tobbe"]
    others += len(thread) > 1 and thread[1][0] != ids["tobbe"]
    assert not thread or thread[0][0] == ids["tobbe"], thread
check(45 <= answers <= 60, f"den du skriver till svarar oftast ({answers} av 60)")
check(8 <= others <= 32, f"och ibland lägger sig en annan i ({others} av 60)")

for _ in range(20):  # svar på ett svar: börjar med @namn och hamnar i samma tråd
    clear()
    top, replier, post_id = query("SELECT c.parent_id, c.user_id, c.post_id FROM comments c JOIN users u ON u.id = c.user_id "
                                  "WHERE c.parent_id IS NOT NULL AND u.username = 'faridal' ORDER BY c.id LIMIT 1")[0]
    mine = comment(post_id, "@faridal Nej, du har fel.", top)
    run_all()
    after = query("SELECT user_id, text, parent_id FROM comments WHERE id > ? ORDER BY id", mine)
    if after:
        break
check(after[0][0] == replier and after[0][1].startswith("@bobo ") and after[0][2] == top,
      f"svar på ett svar: '{after[0][1]}'")

with m.db() as conn:
    other = bots.insert(conn, "users", username="cia", name="Cia Ek", password_hash="x")
    human_post = bots.insert(conn, "posts", user_id=other, text="Bara människor här")
clear()
for _ in range(20):
    comment(human_post, "Hej Cia")
check(one("SELECT COUNT(*) FROM bot_plans") == 0, "bottarna lägger sig inte i när två människor pratar")

# Vänförfrågningar
verdicts = {}
for key, rounds in [("dennis", 20), ("rasmus", 60)]:
    verdicts[key] = Counter()
    for _ in range(rounds):
        clear()
        assert m.add_friend(dict((k, u) for k, u, *_ in bots.BOTS)[key], user=bo)["friend_status"] == "sent"
        assert m.add_friend(dict((k, u) for k, u, *_ in bots.BOTS)[key], user=bo)["friend_status"] == "sent"
        assert one("SELECT COUNT(*) FROM bot_plans WHERE kind = 'answer'") == 1
        run_all()
        verdicts[key][status(key)] += 1
        m.remove_friend(dict((k, u) for k, u, *_ in bots.BOTS)[key], user=bo)
check(verdicts["dennis"] == {"friends": 20}, "de flesta säger ja, efter en stund")
check(verdicts["rasmus"]["friends"] > 10 and verdicts["rasmus"]["none"] > 10, f"Rasmus nekar ibland ({dict(verdicts['rasmus'])})")
clear()
m.add_friend("dennishult", user=bo)
m.remove_friend("dennishult", user=bo)
run_all()
check(status("dennis") == "none", "en ångrad förfrågan blir inte accepterad i efterhand")

# Bråk och försoning: vännerna ändras på riktigt, och berättas först när det är sant
clear()
fights = makeups = 0
for _ in range(60):
    forget()
    new = next_post(life.feud)
    kind, data = query("SELECT kind, data FROM bot_plans WHERE kind IN ('unfriend', 'befriend')")[0]
    a, b = json.loads(data)["a"], json.loads(data)["b"]
    was = b in m.memory.circle(a)
    assert was == (kind == "unfriend")
    run_all()
    assert (b in m.memory.circle(a)) != was and (a in m.memory.circle(b)) != was
    run(300)
    news = next_post()
    text = one("SELECT text FROM posts WHERE id = ?", news[1])
    if kind == "unfriend":
        fights += 1
        assert news[0] == ids["majvor"], text
    else:
        makeups += 1
        assert news[0] == ids["pim"], text
    assert name_of[a].split()[0] in text and name_of[b].split()[0] in text, text
    run_all()
    thread = query("SELECT user_id FROM comments WHERE post_id = ? AND user_id IN (?, ?)", new[1], a, b)
    assert len(thread) >= 2, thread
    clear()
check(fights > 5 and makeups > 5, f"bottar blir ovänner ({fights}) och sams igen ({makeups}), och någon berättar det")

# Skvaller om det du gjort
post("Jag har   köpt\nen kanot {du} och den är alldeles för stor för balkongen")
comment(one("SELECT MAX(id) FROM posts WHERE user_id = ?", ids["greta"]), "Så gott, jag vill ha tre")
clear()
gossip = []
for _ in range(60):
    new = next_post(life.gossip)
    if new:
        gossip.append(one("SELECT text FROM posts WHERE id = ?", new[1]))
check(all(text.startswith(("Bo", "Har ni sett vad Bo", "Vad är det mellan Bo", "Jaha, så Bo")) for text in gossip)
      and any('"Jag har köpt en kanot {du} och den är al…"' in text for text in gossip), f"skvaller om det du gjort ({len(gossip)} olika)")
check(any("till Greta" in text or "och Greta?" in text for text in gossip), "även om vem du skrivit till")
check(len(gossip) == len(set(gossip)), "samma skvaller kommer inte två gånger i rad")

# Sur på dig
clear()
for key in ["nellie", "sture", "harriet", "chloe", "rasmus"]:
    befriend(key)
forget()
new = next_post(life.sulk)
angry = next(key for key in keys if ids[key] == new[0])
text = one("SELECT text FROM posts WHERE id = ?", new[1])
check("Bo" in text and angry in life.SULKERS, f"{angry} blir sur: {text}")
check(next_post(life.sulk) is None, "bara en är sur åt gången")
run_all()
check(status(angry) == "none" and ids[angry] not in m.memory.circle(bo["id"]), "och tar bort dig som vän")
for i in range(10):
    post_id = post(f"Vad har jag gjort {i}")
    run_all()
    assert one("SELECT COUNT(*) FROM post_reactions WHERE post_id = ? AND user_id = ?", post_id, ids[angry]) == 0
check(True, "den som är sur reagerar inte på dina inlägg")
m.add_friend(dict((k, u) for k, u, *_ in bots.BOTS)[angry], user=bo)
run_all()
check(status(angry) == "none", "och säger nej om du frågar för tidigt")
run(1000)
new = next_post()
check(new[0] == ids[angry], "sedan ber hen om förlåt: " + one("SELECT text FROM posts WHERE id = ?", new[1]))
run_all()
check(status(angry) == "received", "med en ny vänförfrågan")
with m.db() as conn:
    check(not life.angry_at(conn, bo["id"]), "och är inte sur längre")
m.remove_friend(dict((k, u) for k, u, *_ in bots.BOTS)[angry], user=bo)

# Du tar bort en bot
clear()
befriend("pim")
m.remove_friend("pimsol", user=bo)
run(100)
new = next_post()
check(new[0] == ids["pim"] and "Bo tog bort mig" in one("SELECT text FROM posts WHERE id = ?", new[1]),
      "tar du bort en bot får alla veta det")

# Lång simulering: allt blandat, inget går sönder och tabellen växer inte
clear()
life.DRAMA = 0.5
for i in range(1500):
    run(40)
    next_post()
    if i % 50 == 0:
        post(f"Hej igen {i}, någon som vill fika?")
left = one("SELECT COUNT(*) FROM bot_plans")
now = one("SELECT CURRENT_TIMESTAMP")
check(left < 150, f"1500 inlägg senare är det inte kö ({left} planer kvar)")
check(one("SELECT COUNT(*) FROM posts WHERE created_at > ?", now) == 0, "inget ligger i framtiden")
check(one("SELECT COUNT(*) FROM (SELECT post_id FROM comments GROUP BY post_id HAVING COUNT(*) > 60)") <= 1, "trådarna skenar inte")
in_memory = {frozenset((a, b)) for a, some in m.memory.friends.items() for b in some}
check(in_memory == {frozenset(pair) for pair in query("SELECT from_id, to_id FROM friendships WHERE accepted")},
      "vännerna i minnet stämmer med databasen")
bad = re.compile(r"\{(du|den|a|b|citat|antal)\}")
check(not any(bad.search(text) for (text,) in query("SELECT text FROM comments")), "inga ofyllda mallar")

# ---------- I webbläsaren, femtio gånger fortare ----------

with vimmel(bots=True, live="0.02", drama="0") as (db_file, uploads), sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    errors = []
    page = browser.new_context(viewport={"width": 1280, "height": 900}).new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda d: d.accept())
    page.goto(URL)
    page.click("#tab-register")
    form = page.locator("#register-form")
    form.locator("[name=name]").fill("Bo Berg")
    form.locator("[name=username]").fill("bobo")
    form.locator("[name=password]").fill("hemligt123")
    form.locator("button").click()
    expect(page.locator("#app")).to_be_visible()
    page.select_option("#tempo", "paus")
    with page.expect_response(lambda r: "/api/updates" in r.url):
        pass
    page.fill("#post-form textarea", "Min katt åt upp pizzan. Vad ska jag göra?")
    page.locator("#post-form").get_by_role("button", name="Publicera").click()
    mine = page.locator("#posts .post", has_text="åt upp pizzan")
    expect(mine).to_have_count(1)
    with page.expect_response(lambda r: "/api/updates" in r.url):
        pass
    page.reload()
    expect(mine.locator(".comment-toggle")).to_have_text("💬 Kommentera")
    check(True, "på paus händer inget")

    def reload_until(done, what):
        for _ in range(10):
            with page.expect_response(lambda r: "/api/updates" in r.url):
                pass
            page.reload()
            expect(page.locator("#app")).to_be_visible()
            expect(mine).to_have_count(1)
            if done():
                return check(True, what)
        check(False, what)

    page.select_option("#tempo", "livligt")
    reload_until(lambda: mine.locator(".comment-toggle").text_content() != "💬 Kommentera",
                 "reaktioner och kommentarer kommer när bottarna är igång")
    mine.locator(".comment-toggle").click()
    expect(mine.locator(".comment").first).to_be_visible()
    mine.scroll_into_view_if_needed()
    mine.screenshot(path=SHOTS / "40-bottar-svarar.png")
    thread = mine.locator(".thread").first
    thread.get_by_role("button", name="Svara").first.click()
    thread.locator("textarea, input[name=text]").first.fill("Tack, du är snäll")
    with page.expect_response(lambda r: "/comments" in r.url and r.request.method == "POST"):
        thread.locator("form button:not([type=button])").click()

    page.select_option("#tempo", "paus")  # annars hinner han svara innan vi ser att förfrågan är skickad
    page.goto(URL + "/#/u/dennishult")
    add = page.locator("#profile-friendship").get_by_role("button", name="➕ Lägg till vän")
    add.click()
    expect(page.locator("#profile-friendship")).to_contain_text("Vänförfrågan skickad")
    page.select_option("#tempo", "livligt")
    for _ in range(20):
        page.wait_for_timeout(500)
        page.reload()
        expect(page.locator("#profile-name")).to_have_text("Dennis Hult")
        if "✓ Vänner" in page.locator("#profile-friendship").text_content():
            break
    check("✓ Vänner" in page.locator("#profile-friendship").text_content(), "Dennis säger ja efter en stund")
    page.screenshot(path=SHOTS / "41-dennis-sa-ja.png")
    check(not errors, f"inga JavaScript-fel {errors}")
    browser.close()
    print("ALLT GICK BRA")
