"""Omröstningar: skapa, rösta, byta, se vänners röster, och bottar som röstar och gör egna."""
import os
import random
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright

from common import PROJECT, SHOTS, URL, check, temp_folder, vimmel

tmp = temp_folder()
os.environ.update(VIMMEL_DB=str(tmp / "regler.db"), VIMMEL_UPLOADS=str(tmp / "uploads"), VIMMEL_BOTS="1",
                  VIMMEL_LIVE="1", VIMMEL_DRAMA="0")
sys.path.insert(0, str(PROJECT))
import bot_clock  # noqa: E402
import bot_polls as bp  # noqa: E402
import botlife as life  # noqa: E402
import bots  # noqa: E402
import main as m  # noqa: E402

random.seed(15)
m.init_db()
with m.db() as conn:
    conn.execute("INSERT INTO users (username, name, password_hash) VALUES ('bobo', 'Bo Berg', 'x')")
    bots.create(conn, m.UPLOADS, m.hasher)
    ids = {key: bot_id for bot_id, key in life.writers(conn)}
m.memory.load()
bo = {"id": 1, "username": "bobo", "name": "Bo Berg"}


def query(sql, *values):
    with m.db() as conn:
        return [tuple(row) for row in conn.execute(sql, values)]


def pass_time(seconds):
    for _ in range(seconds):
        with m.db() as conn:
            list(life.run_plans(conn, 1))


for people, question, options in bp.POLITICS + bp.ORDINARY:
    assert set(people) <= set(ids) and 2 <= len(options) <= 5 and len(set(options)) == len(options), question
    assert all(len(option) <= 80 for option in options) and "{" not in question.format(sak="x", tid="x")
assert all("{" not in line.format(val="x", du="Bo") for lines in bp.COMMENTS.values() for line in lines)
politics = {question for _, question, _ in bp.POLITICS}
check(len(politics) >= 12 and len(bp.ORDINARY) >= 20, "gott om frågor, om påhittade politiker och vanliga saker")

mine = m.create_post(text="Ananas på pizza?", image=None, extend="none", options=["Ja", "Nej"], user=bo)
check([o["text"] for o in mine["poll"]["options"]] == ["Ja", "Nej"] and mine["poll"]["total"] == 0, "en ny omröstning är tom")
pass_time(330)
votes = query("SELECT user_id, option_id FROM poll_votes WHERE post_id = ?", mine["id"])
check(8 <= len(votes) <= 17 and len({user for user, _ in votes}) == len(votes), f"{len(votes)} bottar röstar på din, en gång var")
check(len(m.get_post(mine["id"], user=bo)["poll"]["options"][0]["people"]) == sum(
    option == mine["poll"]["options"][0]["id"] for _, option in votes), "på din egen syns alla som röstat")
gone = m.create_post(text="Tas bort", image=None, extend="none", options=["A", "B"], user=bo)
m.delete_post(gone["id"], user=bo)
pass_time(330)
check(query("SELECT COUNT(*) FROM poll_options")[0][0] == 2, "en borttagen omröstning städas bort, utan fel")

bot_clock.LIVE_SCALE = 0.00001
for _ in range(220):
    bot_clock.bot_tick(bo)
asked = [text for (text,) in query("SELECT DISTINCT posts.text FROM posts JOIN poll_options ON post_id = posts.id WHERE user_id != 1")]
about_politics = sum(text in politics or "Snorre" in text or "val på" in text for text in asked)
check(20 <= len(asked) <= 60 and 3 <= about_politics <= len(asked) - 3,
      f"bottarna gör egna: {len(asked)} på 220 inlägg, {about_politics} om politik")
marks = "".join(str(is_poll) for (is_poll,) in query("SELECT EXISTS (SELECT 1 FROM poll_options WHERE post_id = posts.id) "
                                                     "FROM posts WHERE user_id != 1 AND group_id IS NULL ORDER BY id DESC LIMIT 200"))
longest = max(len(part) for part in marks.split("1"))
check(longest <= bp.AT_LEAST + 1, f"det går aldrig länge mellan dem (som mest {longest} vanliga inlägg i rad)")
check(query("SELECT COUNT(*) FROM (SELECT post_id, COUNT(*) AS n FROM poll_options GROUP BY post_id) WHERE n < 2")[0][0] == 0,
      "alla har minst två svar")


def people(db_file, uploads):
    code = """
import main as m
m.init_db()
with m.db() as c:
    h = m.hasher.hash('hemligt123')
    for u, n in [('anna','Anna Ek'), ('bo','Bo Berg'), ('cia','Cia Dal')]:
        c.execute('INSERT INTO users (username,name,password_hash) VALUES (?,?,?)', (u, n, h))
    c.execute('INSERT INTO friendships (from_id,to_id,accepted) VALUES (1,2,1)')
"""
    subprocess.run([sys.executable, "-c", code], check=True, cwd=PROJECT,
                   env={**os.environ, "VIMMEL_DB": str(db_file), "VIMMEL_UPLOADS": str(uploads), "VIMMEL_BOTS": "0"})


with vimmel(seed=people) as (db_file, uploads), sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    errors = []

    def sign_in(username, scheme="light"):
        page = browser.new_context(viewport={"width": 1280, "height": 900}, color_scheme=scheme).new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(URL)
        form = page.locator("#login-form")
        form.locator("[name=username]").fill(username)
        form.locator("[name=password]").fill("hemligt123")
        form.locator("button").click()
        expect(page.locator("#app")).to_be_visible()
        page.goto(URL + "/#/upptack")
        return page

    anna, bo, cia = sign_in("anna"), sign_in("bo", "dark"), sign_in("cia")
    form, publish = anna.locator("#post-form"), anna.get_by_role("button", name="Publicera")
    error = form.locator(".error")
    anna.click("#poll-toggle")
    answers = anna.locator("#poll-options input")
    expect(answers).to_have_count(2)
    expect(answers.first).to_be_focused()
    answers.nth(0).fill("Kanelbulle")
    publish.click()
    expect(error).to_have_text("Skriv en fråga")
    form.locator("textarea").fill("Bästa <b>fikat</b>?")
    publish.click()
    expect(error).to_have_text("En omröstning ska ha 2 till 5 svar")
    answers.nth(1).fill("kanelbulle ")
    publish.click()
    expect(error).to_have_text("Två svar är likadana")
    answers.nth(1).fill("<i>Semla</i>")
    for _ in range(3):
        anna.click("#poll-more")
    expect(anna.locator("#poll-more")).to_be_hidden()
    anna.screenshot(path=SHOTS / "57-ny-omrostning.png")
    anna.locator("#poll-options button").last.click()
    expect(answers).to_have_count(4)
    answers.nth(2).fill("Inget")
    publish.click()
    card = anna.locator("#posts .post").first
    options = card.locator(".poll-option")
    expect(options.locator(".poll-text")).to_have_text(["Kanelbulle", "<i>Semla</i>", "Inget"])
    expect(anna.locator("#poll-editor")).to_be_hidden()
    check(True, "fel förklaras, tomma svar hoppas över, 2–5 svar")

    for page, number in [(bo, 1), (cia, 1)]:
        row = page.locator("#posts .post").first.locator(".poll-option").nth(number)
        row.click(timeout=15000)
        expect(row).to_have_class("poll-option mine leading")
    expect(options.locator(".poll-percent")).to_have_text(["0 %", "100 %", "0 %"], timeout=12000)
    check(True, "rösterna syns hos den andra av sig själva")
    bo_row = bo.locator("#posts .post").first.locator(".poll-option")
    bo_row.nth(0).click()
    expect(bo_row.locator(".poll-percent")).to_have_text(["50 %", "50 %", "0 %"])
    expect(bo_row.nth(1)).not_to_have_class("poll-option mine leading")
    options.nth(0).click()
    expect(options.locator(".poll-percent")).to_have_text(["67 %", "33 %", "0 %"])
    options.nth(1).hover()
    expect(options.nth(1).locator(".poll-who")).to_be_visible()
    expect(options.nth(1).locator(".poll-who")).to_have_text("Cia Dal")
    anna.screenshot(path=SHOTS / "58-omrostning.png")
    check(True, "man kan byta röst, och på sin egen syns vilka som röstat")

    bo.reload()
    expect(bo_row).to_have_count(3)
    bo_row.nth(0).hover()
    expect(bo_row.nth(0).locator(".poll-who .reactor-name")).to_have_text(["Anna Ek", "Du"])
    bo.screenshot(path=SHOTS / "59-omrostning-dark.png")
    expect(bo_row.nth(1).locator(".poll-who")).to_have_count(0)
    check(True, "på andras syns bara vännerna")
    bo_row.nth(0).click()
    expect(bo_row.nth(0)).not_to_have_class("poll-option mine leading")
    expect(bo.locator("#posts .poll > .muted")).to_have_text("2 röster")
    check(True, "ett klick till tar bort rösten")

    post_id = card.get_attribute("data-id")
    plain = anna.request.post(URL + "/api/posts", form={"text": "Vanligt", "options": ""}).json()
    option = anna.request.get(f"{URL}/api/posts/{post_id}").json()["poll"]["options"][0]["id"]
    put = lambda page, post, value: page.request.put(f"{URL}/api/posts/{post}/vote", data={"option": value}).status
    check(plain["poll"] is None and [put(anna, plain["id"], option), put(anna, post_id, 9999), put(anna, 9999, option),
          put(browser.new_context(), post_id, option)] == [400, 400, 404, 401], "fel nekas")
    check(not errors, f"inga JavaScript-fel {errors}")
    browser.close()
    print("ALLT GICK BRA")
