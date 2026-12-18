"""Äldre inlägg hämtas av sig själva när man scrollar, utan knapp."""
import os
import subprocess
import time

from playwright.sync_api import expect, sync_playwright

from common import PROJECT, SHOTS, URL, check, vimmel


def seed(db_file, uploads):
    code = """
import main as m
m.init_db()
with m.db() as c:
    h = m.hasher.hash('hemligt123')
    for u, n in [('anna', 'Anna Ek'), ('bob', 'Bo Berg'), ('cia', 'Cia Carlsson')]:
        c.execute('INSERT INTO users (username,name,password_hash) VALUES (?,?,?)', (u, n, h))
    for i in range(1, 76):
        c.execute('INSERT INTO posts (user_id,text) VALUES (2,?)', (f'Bo {i}',))
    for i in range(1, 6):
        c.execute('INSERT INTO posts (user_id,text) VALUES (3,?)', (f'Cia {i}',))
"""
    subprocess.run([str(PROJECT / "venv/Scripts/python.exe"), "-c", code], check=True, cwd=PROJECT,
                   env={**os.environ, "VIMMEL_DB": str(db_file), "VIMMEL_UPLOADS": str(uploads),
                        "VIMMEL_BOTS": "0", "PYTHONDONTWRITEBYTECODE": "1"})


with vimmel(seed=seed), sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    errors = []

    def sign_in(height=900):
        context = browser.new_context(viewport={"width": 1280, "height": height})
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: (errors.append("dialog: " + d.message), d.dismiss()))
        page.requested = []
        page.on("request", lambda r: page.requested.append(r.url.split("/api/")[1]) if "/api/posts?" in r.url else None)
        page.goto(URL + "/#/upptack")
        form = page.locator("#login-form")
        form.locator("[name=username]").fill("anna")
        form.locator("[name=password]").fill("hemligt123")
        form.locator("button").click()
        expect(page.locator("#app")).to_be_visible()
        page.click("#tab-explore")
        return page

    to_bottom = "window.scrollTo(0, document.body.scrollHeight)"
    ids = lambda page, list_id="posts": [int(i) for i in page.locator(f"#{list_id} .post").evaluate_all(
        "els => els.map(e => e.dataset.id)")]

    anna = sign_in()
    posts, marker = anna.locator("#posts .post"), anna.locator("#more-posts")
    expect(posts).to_have_count(20)
    anna.wait_for_timeout(600)
    check(posts.count() == 20 and not any("before" in url for url in anna.requested),
          "överst på sidan hämtas bara första sidan")
    check(anna.get_by_role("button", name="Visa fler").count() == 0, "ingen knapp")
    for expected in (40, 60, 80):
        anna.evaluate(to_bottom)
        expect(posts).to_have_count(expected)
        check(True, f"scrollar man ner blir det {expected}")
    check(ids(anna) == list(range(80, 0, -1)), "alla 80 i rätt ordning, inga dubletter")
    divider = anna.locator("#posts > p")
    expect(divider).to_have_count(0)
    anna.evaluate(to_bottom)
    expect(divider).to_have_text("✨ Du har sett allt.")
    expect(marker).to_be_hidden()
    anna.wait_for_timeout(1000)
    pages = [url for url in anna.requested if "before" in url]
    check(posts.count() == 80 and len(pages) == len(set(pages)) == 4,
          f"utan bottar tar det slut med en rad som säger det ({len(pages)} sidor)")
    anna.screenshot(path=SHOTS / "35-slut.png")

    tall = sign_in(height=12000)
    expect(tall.locator("#posts .post")).to_have_count(80)
    check(True, "syns slutet direkt fortsätter den tills allt är hämtat")

    anna.click("#tab-friends")
    expect(anna.locator("#no-posts")).to_be_visible()
    expect(marker).to_be_hidden()
    anna.goto(URL + "/#/u/bob")
    theirs = anna.locator("#profile-posts .post")
    expect(theirs).to_have_count(20)
    anna.evaluate(to_bottom)
    expect(theirs).to_have_count(40)
    anna.screenshot(path=SHOTS / "34-scroll.png")
    anna.goto(URL + "/#/u/cia")
    expect(theirs).to_have_count(5)
    anna.wait_for_timeout(600)
    expect(anna.locator("#more-profile-posts")).to_be_hidden()
    check(theirs.count() == 5, "profilen hämtar också fler, och blandar inte ihop två profiler")

    # Byter man vy medan nästa sida är på väg ska den inte hamna i den nya
    held = []
    anna.route("**/api/posts?*before=*", lambda route: held.append(route))
    anna.goto(URL + "/#/u/bob")
    expect(theirs).to_have_count(20)
    anna.evaluate(to_bottom)
    expect(anna.locator("#more-profile-posts")).to_have_text("Hämtar fler…")
    deadline = time.time() + 5
    while not held and time.time() < deadline:
        anna.wait_for_timeout(50)
    anna.goto(URL + "/#/u/cia")
    expect(theirs).to_have_count(5)
    held[0].continue_()
    anna.unroute("**/api/posts?*before=*")
    anna.wait_for_timeout(800)
    check(theirs.count() == 5, "sent svar från förra vyn slängs")
    anna.goto(URL + "/#/u/bob")
    expect(theirs).to_have_count(20)
    anna.evaluate(to_bottom)
    expect(theirs).to_have_count(40)
    check(True, "och det fortsätter fungera efteråt")

    # Servern går inte att nå: säg till och försök igen
    anna.route("**/api/posts?*before=*", lambda route: route.abort())
    before = len(anna.requested)
    anna.evaluate(to_bottom)
    expect(anna.locator("#more-profile-posts")).to_contain_text("Det gick inte att hämta fler")
    anna.wait_for_timeout(1500)
    check(len(anna.requested) - before == 1, "den hamrar inte på servern vid fel")
    anna.unroute("**/api/posts?*before=*")
    expect(theirs).to_have_count(60, timeout=10000)
    check(True, "den försöker igen av sig själv")

    anna.click("#logout")
    expect(anna.locator("#more-profile-posts")).to_be_hidden()
    anna.wait_for_timeout(500)
    check(not errors, f"inga JavaScript-fel {errors}")
    browser.close()
    print("ALLT GICK BRA")
