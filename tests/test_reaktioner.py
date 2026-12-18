"""Vänners reaktioner syns, och på egna inlägg visas vilka som reagerat när man håller över en emoji."""
import json
import os
import subprocess

from playwright.sync_api import expect, sync_playwright

from common import PROJECT, SHOTS, URL, check, vimmel

NAMES = {"anna": "Anna Ek", "bob": "Bo Berg", "cia": "Cia Carlsson", "dan": "Dan Dahl",
         "eva": "Eva Eriksson", "fia": "<img src=x onerror=alert(1)>"}


def seed(db_file, uploads):
    code = """
import json, sys, main as m
names = json.load(sys.stdin)
m.init_db()
with m.db() as c:
    h = m.hasher.hash('hemligt123')
    for u, n in names.items():
        c.execute('INSERT INTO users (username,name,password_hash) VALUES (?,?,?)', (u, n, h))
    for other in (2, 3, 5):  # annas vänner: bob, cia, eva
        c.execute('INSERT INTO friendships (from_id,to_id,accepted) VALUES (1,?,1)', (other,))
    for user, text in [(4, 'Dans inlägg'), (2, 'Bos inlägg'), (4, 'Bara hjärtan'), (1, 'Annas inlägg'), (1, 'Ingen än')]:
        c.execute('INSERT INTO posts (user_id,text) VALUES (?,?)', (user, text))
    reactions = [(1, 2, '❤️'), (1, 3, '❤️'), (1, 5, '😂'),   # Dans inlägg: tre vänner
                 (2, 4, '🔥'),                                # Bos inlägg: bara en icke-vän
                 (3, 2, '❤️'), (3, 6, '❤️'),                  # en vän och en främling
                 (4, 2, '❤️'), (4, 4, '😂'), (4, 3, '🔥'), (4, 6, '❤️')]
    c.executemany('INSERT INTO post_reactions (post_id,user_id,emoji) VALUES (?,?,?)', reactions)
"""
    subprocess.run([str(PROJECT / "venv/Scripts/python.exe"), "-c", code], check=True, cwd=PROJECT,
                   input=json.dumps(NAMES), text=True,
                   env={**os.environ, "VIMMEL_DB": str(db_file), "VIMMEL_UPLOADS": str(uploads),
                        "VIMMEL_BOTS": "0", "PYTHONDONTWRITEBYTECODE": "1"})


with vimmel(seed=seed), sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    errors = []

    def sign_in(username):
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: (errors.append("dialog: " + d.message), d.dismiss()))
        page.goto(URL + "/#/upptack")
        form = page.locator("#login-form")
        form.locator("[name=username]").fill(username)
        form.locator("[name=password]").fill("hemligt123")
        form.locator("button").click()
        expect(page.locator("#app")).to_be_visible()
        page.click("#tab-explore")
        return page

    anna = sign_in("anna")
    post = lambda page, text: page.locator("#posts .post", has_text=text).first
    line = lambda page, text: post(page, text).locator(".friend-reactions")

    expect(line(anna, "Dans inlägg")).to_contain_text("Dina vänner Eva Eriksson, Cia Carlsson och 1 till har reagerat")
    expect(line(anna, "Dans inlägg")).to_contain_text("😂❤️")
    expect(line(anna, "Dans inlägg").locator(".faces img")).to_have_count(3)
    expect(line(anna, "Bara hjärtan")).to_contain_text("Din vän Bo Berg gillar det här")
    expect(line(anna, "Bos inlägg")).to_have_count(0)
    check(True, "vänners reaktioner syns, andras gör det inte")
    line(anna, "Dans inlägg").get_by_role("link", name="Cia Carlsson").click()
    expect(anna.locator("#profile-name")).to_have_text("Cia Carlsson")
    anna.go_back()

    mine = post(anna, "Annas inlägg")
    who, rows = mine.locator(".who"), mine.locator(".who .reactor")
    names = rows.locator(".reactor-name")
    chip = lambda emoji: mine.locator(".reaction", has_text=emoji)
    expect(who).to_be_hidden()
    chip("❤️").hover()
    expect(who).to_be_visible()
    expect(who).to_contain_text("4 har reagerat")
    expect(names).to_have_text([NAMES["fia"], "Bo Berg", "Cia Carlsson", "Dan Dahl"])
    check(rows.locator("img").count() == 4 and names.locator("img").count() == 0, "HTML i namn visas som text")
    anna.screenshot(path=SHOTS / "32-vilka.png")
    chip("😂").hover()
    expect(names.first).to_have_text("Dan Dahl")
    check(True, "håller man över en emoji visas alla, de med den emojin först")

    rows.first.hover()
    anna.wait_for_timeout(500)
    expect(who).to_be_visible()
    check(True, "listan stannar kvar när musen går in i den")
    anna.mouse.move(5, 300)
    expect(who).to_be_hidden()
    chip("😢").hover()
    anna.wait_for_timeout(200)
    expect(who).to_be_hidden()
    check(True, "försvinner när man går därifrån, och visas inte för en emoji ingen valt")

    chip("🔥").click()
    expect(who).to_contain_text("5 har reagerat")
    expect(names.first).to_have_text("Du")
    expect(chip("🔥")).to_have_text("🔥 2")
    chip("🔥").click()
    expect(who).to_contain_text("4 har reagerat")
    check(True, "listan uppdateras när man själv reagerar och ångrar")
    chip("❤️").hover()
    rows.filter(has_text="Bo Berg").click()
    expect(anna.locator("#profile-name")).to_have_text("Bo Berg")
    check(True, "klick på ett namn i listan går till profilen")
    anna.go_back()

    empty = post(anna, "Ingen än")
    empty.locator(".reaction", has_text="❤️").hover()
    anna.wait_for_timeout(200)
    expect(empty.locator(".who")).to_be_hidden()
    empty.locator(".reaction", has_text="❤️").click()
    expect(empty.locator(".reaction.mine")).to_have_text("❤️ 1")
    expect(empty.locator(".friend-reactions")).to_have_count(0)
    anna.mouse.move(5, 300)
    empty.locator(".reaction", has_text="❤️").hover()
    expect(empty.locator(".who .reactor-name")).to_have_text(["Du"])

    theirs = post(anna, "Dans inlägg")
    theirs.locator(".reaction", has_text="❤️").hover()
    anna.wait_for_timeout(200)
    expect(theirs.locator(".who")).to_be_hidden()
    data = {item["text"]: item["reactions"] for item in anna.request.get(URL + "/api/posts").json()}
    check(data["Dans inlägg"]["who"] == [] and len(data["Annas inlägg"]["who"]) == 4,
          "hela listan skickas bara för egna inlägg")
    bo = sign_in("bob")
    seen = {item["text"]: item["reactions"] for item in bo.request.get(URL + "/api/posts").json()}
    check(seen["Annas inlägg"]["who"] == [] and [f["name"] for f in seen["Annas inlägg"]["friends"]] == [],
          "andra får inte listan, och ser bara sina egna vänners reaktioner")
    expect(line(bo, "Bara hjärtan")).to_have_count(0)

    anna.request.delete(URL + "/api/friends/bob")
    anna.reload()
    expect(line(anna, "Bara hjärtan")).to_have_count(0)
    expect(line(anna, "Dans inlägg")).to_contain_text("Dina vänner Eva Eriksson och Cia Carlsson har reagerat")
    anna.screenshot(path=SHOTS / "33-vanrad.png")
    check(True, "tar man bort en vän försvinner hen ur raden")
    check(not errors, f"inga JavaScript-fel {errors}")
    browser.close()
    print("ALLT GICK BRA")
