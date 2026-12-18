"""Vänförslag: gemensamma vänner först, sedan intressen."""
import json
import os
import random
import sqlite3
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright

from common import PROJECT, SHOTS, URL, check, status, vimmel

NAMES = ["Anna Ek", "Bo Berg", "Cia Carlsson", "Dan Dahl", "Eva Eriksson", "Fia Falk",
         "Gus Grahn", "Hel Holm", "Ivar Ivarsson", "Jan Jonsson", "Kim Karlsson", "Lo Lund"]
INTERESTS = ["Mat", "Fika", "Gaming", "Träning", "Musik", "Film", "Djur"]


def run_seed(db_file, uploads, users, friendships):
    """users = [(användarnamn, namn, intressen)], friendships = [(från, till, accepterad)]"""
    code = """
import json, sys, main as m
users, friendships = json.load(sys.stdin)
m.init_db()
with m.db() as c:
    h = m.hasher.hash('hemligt123')
    for u, n, i in users:
        c.execute('INSERT INTO users (username,name,password_hash,interests) VALUES (?,?,?,?)', (u, n, h, i))
    c.executemany('INSERT INTO friendships (from_id,to_id,accepted) VALUES (?,?,?)', friendships)
"""
    subprocess.run([sys.executable, "-c", code], check=True, cwd=PROJECT,
                   input=json.dumps([users, friendships]), text=True,
                   env={**os.environ, "VIMMEL_DB": str(db_file), "VIMMEL_UPLOADS": str(uploads),
                        "PYTHONDONTWRITEBYTECODE": "1"})


def fixed(db_file, uploads):
    interests = {"anna": "Gaming,Musik,Film", "eva": "Musik", "gus": "Gaming,Musik", "hel": "Film",
                 "lo": "Gaming,Musik,Film"}
    users = [(n.split()[0].lower(), n, interests.get(n.split()[0].lower(), "")) for n in NAMES]
    users[1] = ("bob", "Bo Berg", "")
    ids = {u: i for i, (u, _, _) in enumerate(users, 1)}
    pairs = ["anna bob", "anna cia", "dan bob", "dan cia", "eva bob", "fia cia", "lo bob"]
    friendships = [(ids[a], ids[b], 1) for a, b in (p.split() for p in pairs)]
    friendships += [(ids["anna"], ids["kim"], 0), (ids["lo"], ids["anna"], 0)]
    run_seed(db_file, uploads, users, friendships)


with vimmel(seed=fixed), sync_playwright() as p:
    check(status("/api/suggestions") == 401, "vänförslag kräver inloggning")
    browser = p.chromium.launch(channel="msedge", headless=True)
    errors = []

    def sign_in(username):
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: (errors.append("dialog: " + d.message), d.dismiss()))
        page.goto(URL)
        form = page.locator("#login-form")
        form.locator("[name=username]").fill(username)
        form.locator("[name=password]").fill("hemligt123")
        form.locator("button").click()
        expect(page.locator("#app")).to_be_visible()
        return page

    def api(page, path, method="get", **kw):
        return getattr(page.request, method)(URL + "/api/" + path, **kw)

    anna = sign_in("anna")
    rows = anna.locator("#suggestion-list .suggestion")
    names, reasons = rows.locator("strong"), rows.locator(".muted")
    row = lambda name: rows.filter(has_text=name)

    def listed(*expected):
        full = {n.split()[0].lower(): n for n in NAMES} | {"bob": "Bo Berg"}
        expect(names).to_have_text([full[e] for e in expected])

    listed("dan", "eva", "fia", "gus", "hel")
    expect(reasons).to_have_text(["2 gemensamma vänner", "1 gemensam vän · Gillar också Musik",
                                  "1 gemensam vän", "Gillar också Gaming, Musik", "Gillar också Film"])
    check(True, "rätt ordning och förklaring; vänner och obesvarade förfrågningar saknas")
    anna.screenshot(path=SHOTS / "27-vanforslag.png")

    button = row("Dan Dahl").locator("button")
    button.click()
    expect(button).to_have_text("Skickad ✓")
    expect(button).to_be_disabled()
    listed("dan", "eva", "fia", "gus", "hel")
    anna.reload()
    listed("eva", "fia", "gus", "hel", "jan")
    expect(reasons.last).to_have_text("Nytt ansikte")
    check(True, "Lägg till skickar förfrågan; fylls på med nya ansikten")

    row("Eva Eriksson").get_by_role("link").click()
    expect(anna.locator("#profile-name")).to_have_text("Eva Eriksson")
    listed("eva", "fia", "gus", "hel", "jan")
    row("Eva Eriksson").locator("button").click()
    expect(anna.locator("#profile-friendship")).to_contain_text("Vänförfrågan skickad")
    check(True, "namnet leder till profilen, och den uppdateras när man lägger till")

    anna.goto(URL + "/#/u/jan")
    expect(anna.locator("#profile-name")).to_have_text("Jan Jonsson")
    anna.locator("#profile-friendship").get_by_role("button", name="➕ Lägg till vän").click()
    listed("fia", "gus", "hel", "ivar")
    check(True, "lägger man till från profilen försvinner personen ur förslagen")

    # Minnet följer med
    anna.click("#home-link")
    api(anna, "friends/jan", "delete")
    api(anna, "friends/bob", "delete")
    anna.reload()
    listed("fia", "gus", "hel", "jan", "ivar")
    check(True, "borttagen vän: gemensamma vänner räknas om")
    dan = sign_in("dan")
    api(dan, "friends/anna", "post", data={})
    anna.reload()
    listed("fia", "bob", "gus", "hel", "jan")  # lika många gemensamma: den nyare först
    expect(row("Bo Berg").locator(".muted")).to_have_text("1 gemensam vän")
    check(True, "ny vän: deras vänner föreslås")

    def set_interests(*chosen):
        anna.click("#me-link")
        expect(anna.locator("#profile-name")).to_have_text("Anna Ek")
        anna.click("#edit-profile")
        for box in anna.locator("#interest-options input").all():
            box.set_checked(box.get_attribute("value") in chosen)
        anna.locator("#profile-form").get_by_role("button", name="Spara").click()
        expect(anna.locator("#profile-dialog")).to_be_hidden()

    set_interests()
    listed("fia", "bob", "jan", "ivar", "hel")
    set_interests("Film")
    listed("fia", "bob", "hel", "jan", "ivar")
    expect(row("Hel Holm").locator(".muted")).to_have_text("Gillar också Film")
    check(True, "ändrade intressen slår igenom direkt")

    # Personen hinner fråga innan man trycker
    hel = sign_in("hel")
    api(hel, "friends/anna", "post", data={})
    row("Hel Holm").locator("button").click()
    expect(row("Hel Holm").locator("button")).to_have_text("✓ Vänner")
    # Los förfrågan är kvar, och någon har sagt ja till Annas
    waiting = [person["name"] for person in anna.request.get(URL + "/api/friend-requests").json()]
    notices = [(n["kind"], n["users"][0]["name"]) for n in anna.request.get(URL + "/api/notifications").json()]
    check(waiting == ["Lo Lund"] and notices == [("friend", "Dan Dahl")], f"en förfrågan och en avisering ({waiting}, {notices})")
    expect(anna.locator(".dock-handle .badge")).to_have_text("2")
    check(True, "hade personen redan frågat blir ni vänner direkt")

    ivar = sign_in("ivar")
    expect(ivar.locator("#suggestion-list strong")).to_have_text(
        ["Lo Lund", "Kim Karlsson", "Jan Jonsson", "Hel Holm", "Gus Grahn"])
    expect(ivar.locator("#suggestion-list .muted")).to_have_text(["Nytt ansikte"] * 5)
    check(True, "helt ny utan vänner och intressen får ändå förslag")

    anna.click("#logout")
    expect(anna.locator("#suggestion-list .suggestion")).to_have_count(0)
    check(not errors, f"inga JavaScript-fel {errors}")
    browser.close()


def alone(db_file, uploads):
    run_seed(db_file, uploads, [("ensam", "Ensam Person", "Mat")], [])


with vimmel(seed=alone), sync_playwright() as p:
    api = p.request.new_context(base_url=URL)
    api.post("/api/login", data={"username": "ensam", "password": "hemligt123"})
    check(api.get("/api/suggestions").json() == [], "inga andra användare ger tom lista")
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page()
    page.goto(URL)
    page.locator("#login-form [name=username]").fill("ensam")
    page.locator("#login-form [name=password]").fill("hemligt123")
    page.click("#login-form button")
    expect(page.locator("#no-suggestions")).to_be_visible()
    check(True, "och texten 'Inga förslag just nu'")
    browser.close()

# ---- Slumpade vänskaper, jämfört med en rak uträkning ----
rng = random.Random(7)
COUNT = 90
chosen = {i: set(rng.sample(INTERESTS, rng.choice([0, 0, 1, 2, 3]))) for i in range(1, COUNT + 1)}
links = {}
for _ in range(220):
    a, b = rng.sample(range(1, COUNT + 1), 2)
    links[frozenset((a, b))] = (a, b, int(rng.random() < 0.85))


def randomized(db_file, uploads):
    users = [(f"u{i}", f"Person {i}", ",".join(x for x in INTERESTS if x in chosen[i]))
             for i in range(1, COUNT + 1)]
    run_seed(db_file, uploads, users, list(links.values()))


def expected(me):
    friends = {i: set() for i in range(1, COUNT + 1)}
    for a, b, accepted in links.values():
        if accepted:
            friends[a].add(b)
            friends[b].add(a)
    skip = {me} | {x for pair in links if me in pair for x in pair}
    scored = [(len(friends[me] & friends[v]), len(chosen[me] & chosen[v]), v)
              for v in range(1, COUNT + 1) if v not in skip]
    best = [v for m, s, v in sorted(scored, reverse=True) if m or s][:5]
    rest = [v for v in range(COUNT, 0, -1) if v not in skip and v not in best]
    return [(f"u{v}", len(friends[me] & friends[v]), sorted(chosen[me] & chosen[v]))
            for v in best + rest[: 5 - len(best)]]


with vimmel(seed=randomized), sync_playwright() as p:
    wrong = []
    for me in range(1, COUNT + 1, 3):
        api = p.request.new_context(base_url=URL)
        api.post("/api/login", data={"username": f"u{me}", "password": "hemligt123"})
        got = [(u["username"], u["mutual"], sorted(u["interests"])) for u in api.get("/api/suggestions").json()]
        if got != expected(me):
            wrong.append((me, got, expected(me)))
        api.dispose()
    check(not wrong, f"30 slumpade användare får rätt förslag {wrong[:1]}")
    print("ALLT GICK BRA")
