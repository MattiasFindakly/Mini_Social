"""Händelser: bottarna lägger ut nya, och svar hamnar i chatten åt båda hållen."""
import os
import random
import sqlite3
import sys

from playwright.sync_api import expect, sync_playwright

from common import PROJECT, SHOTS, URL, check, temp_folder, vimmel

tmp = temp_folder()
os.environ.update(VIMMEL_DB=str(tmp / "regler.db"), VIMMEL_UPLOADS=str(tmp / "uploads"), VIMMEL_BOTS="1",
                  VIMMEL_LIVE="1", VIMMEL_DRAMA="0")
sys.path.insert(0, str(PROJECT))
import bot_clock  # noqa: E402
import bot_stories as bs  # noqa: E402
import botlife as life  # noqa: E402
import bots  # noqa: E402
import main as m  # noqa: E402
import stories  # noqa: E402

random.seed(14)
m.init_db()
with m.db() as conn:
    conn.execute("INSERT INTO users (username, name, password_hash) VALUES ('bobo', 'Bo Berg', 'x')")
    bots.create(conn, m.UPLOADS, m.hasher)
    ids = {key: bot_id for bot_id, key in life.writers(conn)}
    for key in ("pim", "majvor", "tobbe"):
        life.do_befriend(conn, ids[key], 1)
m.memory.load()
bo = {"id": 1, "username": "bobo", "name": "Bo Berg"}


def query(sql, *values):
    with m.db() as conn:
        return [tuple(row) for row in conn.execute(sql, values)]


def pass_time(seconds):
    for _ in range(seconds):
        with m.db() as conn:
            list(life.run_plans(conn, 1))


slots = {slot: max(options, key=len) for slot, options in bots.WORDS.items()}
assert set(bs.STORY_LINES) == set(ids)
for line in [line for lines in bs.STORY_LINES.values() for line in lines]:
    kind, text = line if isinstance(line, tuple) else (None, line)
    assert (kind is None or kind in bots.PICTURES) and len(text.format(**slots)) <= 200 and "{" not in text.format(**slots)
for group in (bs.COMMENTS, life.STORY_THANKS):
    assert set(group) <= {*ids, "sv", "en"} and all("{" not in line.format(du="Bo") for lines in group.values() for line in lines)
check(True, "alla bottars händelser går att fylla i")

with m.db() as conn:
    for _ in range(100):
        bs.new_story(conn)
    recent = bs.bot_stories(conn)
per_bot = [sum(row["user_id"] == i for row in recent) for i in ids.values()]
check(max(per_bot) == 3 and sum(per_bot) > 40, f"de lägger ut nya, men högst tre var ({sum(per_bot)} totalt)")
check(len({row["text"] for row in recent}) == len(recent), "och ingen likadan två gånger")
images = {name for (name,) in query("SELECT image FROM stories WHERE image IS NOT NULL")}
check(images and all((tmp / "uploads" / name).exists() for name in images), "med ritade bilder")

with m.db() as conn:
    conn.execute("UPDATE stories SET created_at = datetime('now', '-3 days')")
    conn.execute("INSERT INTO stories (user_id, text, created_at) VALUES (1, 'min gamla', datetime('now', '-3 days'))")
    bs.remove_old(conn)
check(query("SELECT text FROM stories") == [("min gamla",)] and not any((tmp / "uploads" / n).exists() for n in images),
      "bottarnas gamla städas bort, inte dina")
groups = stories.list_stories(user=bo)
check(sum(len(g["stories"]) for g in groups) == bs.AT_LEAST and stories.list_stories(user=bo) == groups,
      "är det tomt fylls det på med några från dagen, en gång")
with m.db() as conn:
    conn.execute("DELETE FROM stories WHERE user_id != 1")
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('tempo', 'paus')")
check(stories.list_stories(user=bo) == [], "men inte när bottarna är pausade")

# Dina händelser
answers = []
for _ in range(15):
    with m.db() as conn:
        conn.execute("DELETE FROM messages")
        conn.execute("DELETE FROM bot_plans")
    story = stories.create_story(text="Jag hatar skatten", image=None, words="pengar", user=bo)["id"]
    pass_time(260)
    got = query("SELECT from_id, text, to_story, story_id FROM messages WHERE to_id = 1")
    assert 1 <= len(got) <= 3 and all(row[2:] == (1, story) for row in got), got
    answers += got
check({i for i, *_ in answers} == {ids[k] for k in ("pim", "majvor", "tobbe")}, "bara vänner svarar, 1–3 åt gången")
check(any(text in bots.REACTIONS for _, text, *_ in answers), "ibland med en emoji")
check(any("kakan" in text or "graf" in text for _, text, *_ in answers), "ibland om det som stod")
with m.db() as conn:
    conn.execute("DELETE FROM messages")
    conn.execute("DELETE FROM bot_plans")
story = stories.create_story(text="Försvinner snart", image=None, words="", user=bo)["id"]
stories.delete_story(story, user=bo)
pass_time(260)
check(query("SELECT * FROM messages") == [], "tar man bort händelsen kommer inga svar")

# Bottarnas händelser
with m.db() as conn:
    target = bots.insert(conn, "stories", user_id=ids["lova"], text="✨")
stories.reply_to_story(target, text="🔥", user=bo)
pass_time(60)
reply = query("SELECT text FROM messages WHERE from_id = ?", ids["lova"])
check(reply and reply[0][0] in [line.format(du="Bo") for line in life.STORY_THANKS["lova"]], f"en emoji får svar: {reply[0][0]}")

with m.db() as conn:
    conn.execute("DELETE FROM stories")
    conn.execute("UPDATE settings SET value = 'livligt' WHERE key = 'tempo'")
bot_clock.LIVE_SCALE = 0.00001
for _ in range(80):
    bot_clock.bot_tick(bo)
count = query("SELECT COUNT(*) FROM stories")[0][0]
check(1 <= count <= 25, f"det kommer en händelse då och då bland inläggen ({count} på 80)")

# ---------- I webbläsaren ----------

with vimmel(live="0.02", bots=True) as (db_file, uploads), sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    errors = []
    page = browser.new_context(viewport={"width": 1280, "height": 900}).new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda d: d.accept())
    page.goto(URL)
    page.click("#tab-register")
    form = page.locator("#register-form")
    form.locator("[name=name]").fill("Eva Ny")
    form.locator("[name=username]").fill("eva")
    form.locator("[name=password]").fill("hemligt123")
    form.locator("button").click()
    expect(page.locator("#app")).to_be_visible()
    page.select_option("#tempo", "paus")
    page.goto(URL + "/#/upptack")
    circle = page.locator("#stories .story", has_text="Vanja Storm").first
    circle.click()
    viewer = page.locator("#viewer")
    expect(viewer).to_be_visible()
    field = page.locator("#viewer-reply input")
    expect(field).to_have_attribute("placeholder", "Svara Vanja…")
    text = page.locator("#viewer-text").text_content()
    field.click()
    page.keyboard.type("Vad menar du?")
    page.keyboard.press("ArrowLeft")
    page.wait_for_timeout(5500)
    check(page.locator("#viewer-text").text_content() == text and "paused" in viewer.get_attribute("class"),
          "händelsen står still medan man skriver")
    page.keyboard.press("Enter")
    expect(page.locator("#viewer-sent")).to_have_text("Skickat till chatten ✓")
    page.get_by_role("button", name="Skicka ❤️").click()
    expect(page.locator("#viewer-sent")).to_have_text("❤️ Skickat till chatten ✓")
    page.screenshot(path=SHOTS / "55-svara-handelse.png")
    expect(page.locator("#viewer-who")).not_to_contain_text("Vanja", timeout=8000)
    check(True, "och går vidare när svaret är skickat")
    viewer.locator(".close").click()
    page.select_option("#tempo", "lagom")
    page.goto(URL + "/#/m/vanjastorm")
    expect(page.locator(".message.mine")).to_have_count(2)
    expect(page.locator(".message.mine .chat-story").first).to_contain_text("Du svarade på en händelse")
    expect(page.locator(".message:not(.mine):not(.typing)").first).to_be_visible(timeout=15000)
    page.wait_for_timeout(500)
    page.screenshot(path=SHOTS / "56-handelse-i-chatten.png")
    check(True, "svaret syns i chatten med händelsen, och Vanja svarar")

    # Nya dyker upp av sig själva
    page.goto(URL + "/#/upptack")
    expect(page.locator("#stories .story").nth(3)).to_be_visible()
    page.select_option("#tempo", "paus")
    conn = sqlite3.connect(db_file, timeout=10)
    conn.execute("INSERT INTO stories (user_id, text) SELECT id, 'ny!' FROM users WHERE username = 'samriv'")
    conn.commit()
    conn.close()
    page.wait_for_function("storyGroups.some((g) => g.stories.some((s) => s.text === 'ny!'))", timeout=15000)
    check(True, "nya händelser dyker upp av sig själva")

    # Redigeraren skickar med orden
    page.evaluate("fetch('/api/friends/pimsol', {method: 'POST'})")
    page.click(".add-story")
    page.get_by_role("button", name="Aa Text").click()
    page.fill("#story-text", "Grattis till mig")
    page.evaluate("""() => {
        const real = window.fetch;
        window.fetch = (url, options) => {
            if (options?.body instanceof FormData) window.sentWords = options.body.get("words");
            return real(url, options);
        };
    }""")
    page.locator("#story-form").get_by_role("button", name="Lägg ut").click()
    expect(page.locator("#story-dialog")).to_be_hidden()
    check(page.evaluate("sentWords") == "Grattis till mig", "orden på bilden följer med")
    page.locator("#stories .story").first.click()
    expect(viewer).to_be_visible()
    expect(page.locator("#viewer-reply")).to_be_hidden()
    own = page.evaluate("storyGroups.find((g) => g.user.id === me.id).stories[0].id")
    status = lambda story, text: page.request.post(f"{URL}/api/stories/{story}/reply", form={"text": text}).status
    other = page.evaluate("storyGroups.find((g) => g.user.id !== me.id).stories[0].id")
    check([status(own, "hej"), status(other, "  "), status(999999, "hej"), status(other, "x" * 501)] == [400, 400, 404, 400],
          "man svarar inte på sig själv, och fel nekas")
    check(not errors, f"inga JavaScript-fel {errors}")
    browser.close()
    print("ALLT GICK BRA")
