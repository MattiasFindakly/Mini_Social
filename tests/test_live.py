"""Bottarna skriver medan man tittar, inläggen dyker upp av sig själva och tempot går att styra."""
import os
import sqlite3
import subprocess
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from playwright.sync_api import expect, sync_playwright

from common import PROJECT, SHOTS, URL, check, vimmel

# lagom = 4 s, livligt = 1,2 s mellan inläggen
with vimmel(bots=True, live="0.1") as (db_file, uploads), sync_playwright() as p:
    def one(sql, *values):
        conn = sqlite3.connect(db_file, timeout=10)
        value = conn.execute(sql, values).fetchone()[0]
        conn.close()
        return value

    total = lambda: one("SELECT COUNT(*) FROM posts")

    code = """
import bots
words = {k: v for k, v in bots.WORDS.items()}
keys = [key for key, *_ in bots.BOTS]
assert set(bots.LINES) == set(keys), set(keys) ^ set(bots.LINES)
for key, lines in bots.LINES.items():
    for line in lines:
        for i in range(8):
            text = line.format(**{k: v[i % len(v)] for k, v in words.items()}, du='Bo')
            assert 0 < len(text) <= 5000 and '{' not in text, text
"""
    subprocess.run([sys.executable, "-c", code], check=True, cwd=PROJECT,
                   env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    check(True, "alla 20 bottar har mallar och alla går att fylla i")

    history = total()
    time_before = total()
    browser = p.chromium.launch(channel="msedge", headless=True)
    errors = []
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    page = context.new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda d: d.accept())
    polls = []
    page.on("request", lambda r: polls.append(r.url) if "/api/updates" in r.url else None)

    page.wait_for_timeout(1000)
    check(total() == history, "ingen tittar: inget skrivs")
    page.goto(URL + "/#/upptack")
    page.click("#tab-register")
    form = page.locator("#register-form")
    form.locator("[name=name]").fill("Bo Berg")
    form.locator("[name=username]").fill("bobo")
    form.locator("[name=password]").fill("hemligt123")
    form.locator("button").click()
    expect(page.locator("#app")).to_be_visible()
    page.click("#tab-explore")
    posts = page.locator("#posts .post")
    expect(posts).to_have_count(20)
    expect(page.locator("#tempo")).to_have_value("lagom")
    newest = int(posts.first.get_attribute("data-id"))
    expect(posts).to_have_count(21, timeout=12000)
    top = int(posts.first.get_attribute("data-id"))
    check(top > newest, "ett nytt inlägg dyker upp överst av sig självt")
    check(one("SELECT u.is_bot FROM posts p JOIN users u ON u.id = p.user_id WHERE p.id = ?", top) == 1,
          "skrivet av en bot")
    check(one("SELECT ABS(strftime('%s','now') - strftime('%s', created_at)) FROM posts WHERE id = ?", top) < 30,
          "med rätt tid")
    page.screenshot(path=SHOTS / "38-nytt-inlagg.png")

    # Tempot
    page.select_option("#tempo", "paus")
    page.wait_for_timeout(1000)
    quiet = total()
    page.wait_for_timeout(11000)
    check(total() == quiet, "pausat: inget nytt på elva sekunder")
    page.reload()
    expect(page.locator("#tempo")).to_have_value("paus")
    check(True, "tempot sparas")
    page.click("#tab-explore")
    expect(posts).to_have_count(20)

    # Läser man längre ner ska vyn inte hoppa
    page.evaluate("window.scrollTo(0, 1500)")
    page.wait_for_timeout(300)
    anchor = int(page.evaluate("""() => [...document.querySelectorAll('#posts .post')]
        .find((c) => c.getBoundingClientRect().top > 100).dataset.id"""))
    place = lambda: page.locator(f'#posts .post[data-id="{anchor}"]').first.bounding_box()["y"]
    before, shown = place(), posts.count()
    page.select_option("#tempo", "livligt")
    expect(posts).not_to_have_count(shown, timeout=12000)
    page.wait_for_timeout(300)
    check(abs(place() - before) < 3, f"vyn ligger still när något nytt kommer ({before} -> {place()})")
    page.select_option("#tempo", "paus")

    # Många frågar samtidigt: fortfarande högst ett inlägg
    page.wait_for_timeout(2000)
    page.goto(URL + "/#/u/bobo")
    expect(page.locator("#profile-name")).to_have_text("Bo Berg")
    cookie = "; ".join(f"{c['name']}={c['value']}" for c in context.cookies())
    asked = len(polls)

    def ask(_):
        request = urllib.request.Request(URL + "/api/updates?after=0", headers={"Cookie": cookie})
        with urllib.request.urlopen(request) as response:
            return response.status

    page.request.put(URL + "/api/tempo", data={"tempo": "lugnt"})  # 12 s
    page.wait_for_timeout(12500)
    # Gruppernas inlägg kommer utöver det vanliga och syns inte i Upptäck
    in_feed = lambda: one("SELECT COUNT(*) FROM posts WHERE group_id IS NULL")
    count = in_feed()
    with ThreadPoolExecutor(12) as pool:
        codes = list(pool.map(ask, range(48)))
    check(set(codes) == {200} and in_feed() == count + 1, f"48 samtidiga frågor ger ett enda inlägg ({in_feed() - count})")
    check(len(polls) == asked, "på profilsidan frågar sidan inte")
    check(page.request.put(URL + "/api/tempo", data={"tempo": "turbo"}).status == 400, "okänt tempo nekas")
    check(browser.new_context().request.get(URL + "/api/updates").status == 401, "utloggad får inget")

    # Vänner-flödet får också nytt, från bottar man är vän med
    for name in ["pimsol", "vanjastorm", "majvoro", "tobbew", "faridal", "vrang"]:
        page.request.post(URL + f"/api/friends/{name}", data={})
    page.request.put(URL + "/api/tempo", data={"tempo": "livligt"})
    page.goto(URL + "/#/")
    expect(posts.first).to_be_visible()
    top = int(posts.first.get_attribute("data-id"))
    expect.poll = None
    for _ in range(60):
        page.wait_for_timeout(500)
        if int(posts.first.get_attribute("data-id")) > top:
            break
    top_after = int(posts.first.get_attribute("data-id"))
    check(top_after > top, "nytt dyker upp även under Vänner")
    check(one("SELECT COUNT(*) FROM friendships f JOIN posts p ON p.id = ? WHERE f.accepted AND "
              "p.user_id IN (f.from_id, f.to_id) AND (SELECT id FROM users WHERE username='bobo') "
              "IN (f.from_id, f.to_id)", top_after) == 1, "och bara från vänner")

    # Längst ner fylls det på med äldre inlägg, aldrig samma två gånger
    page.select_option("#tempo", "paus")
    page.wait_for_timeout(1000)

    def scroll_far(rounds):
        counts = [posts.count()]
        for _ in range(rounds):
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            expect(posts).not_to_have_count(counts[-1], timeout=8000)
            page.wait_for_timeout(500)
            counts.append(posts.count())
        return counts

    def shown():
        return page.evaluate("""() => [...document.querySelectorAll('#posts .post')].map((c) => +c.dataset.id)""")

    page.click("#tab-explore")
    expect(posts).to_have_count(20)
    history, showing = total(), in_feed()
    counts = scroll_far(8)
    ids = shown()
    check(counts[-1] >= showing + 80 and len(set(ids)) == len(ids),
          f"Upptäck tar inte slut och visar aldrig samma inlägg igen ({counts})")
    check(page.locator("#posts > p").count() == 0, "ingen 'börjar om'-rad")
    marks = ",".join("?" * len(ids))
    conn = sqlite3.connect(db_file)
    rows = {r[0]: r[1:] for r in conn.execute(f"SELECT id, created_at, text FROM posts WHERE id IN ({marks})", ids)}
    times = [rows[i][0] for i in ids]
    check(times == sorted(times, reverse=True), "äldre ju längre ner man kommer")
    made = [i for i in ids if i > history]
    texts = [rows[i][1] for i in made]
    check(len(set(texts)) > len(texts) * 0.85, f"nya texter: {len(set(texts))} olika av {len(texts)}")
    reacted = conn.execute(f"SELECT COUNT(DISTINCT post_id) FROM post_reactions WHERE post_id IN ({marks})", made
                           if len(made) == len(ids) else (made + [0] * (len(ids) - len(made)))).fetchone()[0]
    commented = conn.execute("SELECT COUNT(*) FROM comments WHERE post_id > ?", (history,)).fetchone()[0]
    pictures = conn.execute("SELECT COUNT(*) FROM posts WHERE id > ? AND image IS NOT NULL", (history,)).fetchone()[0]
    check(reacted > len(made) / 2 and commented > 20, f"med reaktioner ({reacted}) och kommentarer ({commented})")
    check(pictures > 0, f"ibland en bild ({pictures})")
    conn.close()
    page.screenshot(path=SHOTS / "39-langt-ner.png")

    page.click("#tab-friends")
    expect(posts.first).to_be_visible()
    page.wait_for_timeout(1000)
    scroll_far(3)
    friends = {r[0] for r in [(one("SELECT id FROM users WHERE username = ?", name),) for name in
               ["bobo", "pimsol", "vanjastorm", "majvoro", "tobbew", "faridal", "vrang"]]}
    conn = sqlite3.connect(db_file)
    ids = shown()
    marks = ",".join("?" * len(ids))
    authors = {r[0] for r in conn.execute(f"SELECT user_id FROM posts WHERE id IN ({marks})", ids)}
    conn.close()
    check(authors <= friends and len(ids) == len(set(ids)) >= 60, f"Vänner fylls också på, bara med vänner ({len(ids)})")

    # Utan vänner finns inget att fylla på med i Vänner
    ensam = browser.new_context(viewport={"width": 1280, "height": 900}).new_page()
    ensam.on("pageerror", lambda e: errors.append(str(e)))
    ensam.goto(URL)
    ensam.click("#tab-register")
    form = ensam.locator("#register-form")
    form.locator("[name=name]").fill("Ensam Ek")
    form.locator("[name=username]").fill("ensam")
    form.locator("[name=password]").fill("hemligt123")
    form.locator("button").click()
    expect(ensam.locator("#app")).to_be_visible()
    ensam.fill("#post-form textarea", "Hallå?")
    ensam.locator("#post-form").get_by_role("button", name="Publicera").click()
    expect(ensam.locator("#posts .post")).to_have_count(1)
    ensam.reload()
    expect(ensam.locator("#posts > p")).to_have_text("✨ Du har sett allt. Lägg till fler vänner så finns det mer att läsa.")
    check(ensam.locator("#posts .post").count() == 1, "utan vänner säger Vänner vad man kan göra")
    check(not errors, f"inga JavaScript-fel {errors}")
    browser.close()
    print("ALLT GICK BRA")
