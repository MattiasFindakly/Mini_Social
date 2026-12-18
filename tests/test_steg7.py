"""Vänflöde, Upptäck, fler sidor, gillade och flödet i minnet."""
import json
import os
import sqlite3
import subprocess
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from playwright.sync_api import expect, sync_playwright

from common import PROJECT, SHOTS, URL, check, vimmel


def seed(db_file, uploads):
    """Fyller databasen innan servern startar, så att minnet måste läsas in från den."""
    code = """
import main as m
m.init_db()
with m.db() as c:
    h = m.hasher.hash('hemligt123')
    for u, n in (('anna','Anna Ek'), ('bob','Bo Berg'), ('cia','Cia Carlsson')):
        c.execute('INSERT INTO users (username,name,password_hash) VALUES (?,?,?)', (u, n, h))
    c.execute('INSERT INTO friendships (from_id,to_id,accepted) VALUES (2,1,1)')
    for user, text in [(1,'A1'), (2,'B1'), (3,'C1')] + [(2, f'B extra {i}') for i in range(24)]:
        c.execute('INSERT INTO posts (user_id,text) VALUES (?,?)', (user, text))
"""
    subprocess.run([str(PROJECT / "venv/Scripts/python.exe"), "-c", code], check=True, cwd=PROJECT,
                   env={**os.environ, "VIMMEL_DB": str(db_file), "VIMMEL_UPLOADS": str(uploads),
                        "PYTHONDONTWRITEBYTECODE": "1"})


with vimmel(seed=seed) as (db_file, uploads), sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    errors = []

    def sign_in(username, name=None):
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: (errors.append("dialog: " + d.message), d.dismiss()))
        page.goto(URL)
        tab, form_id = ("#tab-register", "#register-form") if name else ("#tab-login", "#login-form")
        page.click(tab)
        form = page.locator(form_id)
        if name:
            form.locator("[name=name]").fill(name)
        form.locator("[name=username]").fill(username)
        form.locator("[name=password]").fill("hemligt123")
        form.locator("button").click()
        expect(page.locator("#app")).to_be_visible()
        return page

    def api(page, path, method="get", **kw):
        return getattr(page.request, method)(URL + "/api/" + path, **kw)

    def feed_texts(page, feed="friends"):
        found, before = [], ""
        while True:
            posts = api(page, f"posts?feed={feed}{before}").json()
            found += [post["text"] for post in posts]
            if len(posts) < 20:
                return found
            before = f"&before={posts[-1]['id']}"

    anna, bo, cia = sign_in("anna"), sign_in("bob"), sign_in("cia")
    posts, more = anna.locator("#posts .post"), anna.locator("#more-posts")
    friends_tab, explore_tab = anna.locator("#tab-friends"), anna.locator("#tab-explore")

    expect(friends_tab).to_have_class("tab active")
    expect(posts).to_have_count(20)
    expect(more).to_be_visible()
    more.scroll_into_view_if_needed()
    expect(posts).to_have_count(26)
    ids = [int(i) for i in posts.evaluate_all("els => els.map(e => e.dataset.id)")]
    check(ids == sorted(set(ids), reverse=True), "nyast först, inga dubletter, över två sidor")
    check(posts.locator(".original .post-text", has_text="C1").count() == 0, "vänflödet visar inte icke-vänner")

    explore_tab.click()
    expect(explore_tab).to_have_class("tab active")
    expect(posts).to_have_count(20)
    more.scroll_into_view_if_needed()
    expect(posts).to_have_count(27)
    expect(posts.locator(".post-text", has_text="C1")).to_have_count(1)
    anna.go_back()
    expect(friends_tab).to_have_class("tab active")
    expect(posts).to_have_count(20)
    anna.go_forward()
    anna.click("#home-link")
    expect(friends_tab).to_have_class("tab active")
    check(True, "Upptäck visar alla, bakåtknappen och Vimmel funkar")
    anna.screenshot(path=SHOTS / "20-vanflode.png")

    dan = sign_in("dan", "Dan Dahl")
    expect(dan.locator("#posts .post")).to_have_count(0)
    expect(dan.locator("#no-posts")).to_contain_text("Hitta folk under Upptäck")
    dan.click("#tab-explore")
    expect(dan.locator("#posts .post")).to_have_count(20)
    expect(dan.locator("#no-posts")).to_be_hidden()
    check(True, "ny användare: tomt vänflöde med tips")

    # Minnet följer med när saker ändras
    api(cia, "posts", "post", multipart={"text": "C2"})
    check("C2" not in feed_texts(anna), "icke-väns nya inlägg syns inte")
    api(anna, "friends/cia", "post", data={})
    check("C2" not in feed_texts(anna), "en obesvarad förfrågan ändrar inte flödet")
    api(cia, "friends/anna", "post", data={})
    extra = [f"B extra {i}" for i in range(23, -1, -1)]
    check(feed_texts(anna) == ["C2", *extra, "C1", "B1", "A1"], "ny vän: alla inläggen dyker upp i rätt ordning")
    check(feed_texts(cia) == ["C2", "C1", "A1"], "även åt andra hållet, men inte vännens vänner")
    api(anna, "friends/bob", "delete")
    check(feed_texts(anna) == ["C2", "C1", "A1"], "borttagen vän försvinner ur flödet")
    api(anna, "friends/bob", "post", data={})
    api(bo, "friends/anna", "post", data={})
    check(feed_texts(anna) == ["C2", *extra, "C1", "B1", "A1"], "vän igen: inläggen är tillbaka")

    composer = anna.locator("#post-form")
    anna.reload()
    composer.locator("textarea").fill("A2")
    composer.get_by_role("button", name="Publicera").click()
    expect(posts.first.locator(".post-text")).to_have_text("A2")
    check(feed_texts(bo)[0] == "A2", "nytt inlägg når vännen")
    new_id = api(anna, "posts").json()[0]["id"]
    api(anna, f"posts/{new_id}", "delete")
    check(feed_texts(bo) == [*extra, "B1", "A1"], "borttaget inlägg försvinner")
    api(anna, "posts", "post", multipart={"text": "A3"})  # kan få samma id igen
    check(feed_texts(bo) == ["A3", *extra, "B1", "A1"], "återanvänt id hanteras")

    # Händelser följer fliken
    api(bo, "stories", "post", multipart={"text": "Bos dag"})
    api(dan, "stories", "post", multipart={"text": "Dans dag"})
    anna.reload()
    names = anna.locator("#stories .story-name")
    expect(names).to_have_text(["Din händelse", "Bo Berg"])
    explore_tab.click()
    expect(names).to_have_text(["Din händelse", "Dan Dahl", "Bo Berg"])
    check(True, "händelser: vänners på Vänner, allas på Upptäck")

    # Gillade
    conn = sqlite3.connect(db_file)
    by_text = dict(conn.execute("SELECT text, id FROM posts"))
    conn.close()
    for text, emoji in [("B extra 23", "❤️"), ("C2", "😂"), ("A1", "❤️"), ("C1", "❤️")]:
        api(anna, f"posts/{by_text[text]}/reaction", "post", data={"emoji": emoji})
    anna.click("#me-link")
    tabs, liked = anna.locator("#profile-tabs"), anna.locator("#profile-posts .original .post-text")
    expect(tabs).to_be_visible()
    expect(anna.locator("#show-likes-row")).to_be_hidden()
    anna.click("#profile-tab-likes")
    expect(liked).to_have_text(["C1", "A1", "B extra 23"])
    expect(anna.locator("#show-likes")).not_to_be_checked()
    check(True, "Gillade visar bara ❤️, senast gillade först")

    bo.goto(URL + "/#/u/anna/gillade")
    expect(bo.locator("#profile-name")).to_have_text("Anna Ek")
    expect(bo.locator("#profile-tabs")).to_be_hidden()
    expect(bo.locator("#show-likes-row")).to_be_hidden()
    expect(bo.locator("#profile-posts .post-text", has_text="C1")).to_have_count(0)
    check(api(bo, "users/anna/likes").status == 403, "dolt för andra från början")

    anna.locator("#show-likes").check()
    expect(anna.locator("#likes-saved")).to_have_text("Sparat ✓")
    anna.screenshot(path=SHOTS / "21-gillade.png")
    bo.reload()
    expect(bo.locator("#profile-tabs")).to_be_visible()
    expect(bo.locator("#profile-posts .original .post-text")).to_have_text(["C1", "A1", "B extra 23"])
    expect(bo.locator("#show-likes-row")).to_be_hidden()
    check(True, "när man slår på det kan andra se")
    anna.locator("#show-likes").uncheck()
    expect(anna.locator("#likes-saved")).to_have_text("Sparat ✓")
    check(api(bo, "users/anna/likes").status == 403, "och slår av igen")

    anna.locator("#profile-posts .post", has_text="C1").locator(".reaction", has_text="😂").click()
    expect(anna.locator("#profile-posts .post", has_text="C1").locator(".reaction.mine")).to_contain_text("😂")
    anna.reload()
    expect(liked).to_have_text(["A1", "B extra 23"])
    bo.goto(URL + "/#/u/bob/gillade")
    expect(bo.locator("#no-profile-posts")).to_have_text("Inga gillade inlägg än.")
    check(True, "byter man reaktion försvinner inlägget ur Gillade")

    # Fler sidor på profilen
    bo.click("#profile-tab-posts")
    theirs = bo.locator("#profile-posts .post")
    expect(theirs).to_have_count(20)
    bo.locator("#more-profile-posts").scroll_into_view_if_needed()
    expect(theirs).to_have_count(25)
    expect(bo.locator("#more-profile-posts")).to_be_hidden()
    check(True, "fler sidor på profilen hämtas vid scroll")

    # Många samtidiga anrop
    cookie = "; ".join(f"{c['name']}={c['value']}" for c in anna.context.cookies())

    def call(i):
        kind = i % 4
        headers = {"Cookie": cookie}
        data, method, path = None, "GET", "/api/posts?feed=friends"
        if kind == 1:
            path, method = "/api/posts", "POST"
            data = f"text=samtidigt+{i}".encode()
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        elif kind == 2:
            path, method = "/api/friends/cia", "DELETE" if i % 8 == 2 else "POST"
            if method == "POST":
                data, headers["Content-Type"] = b"{}", "application/json"
        with urllib.request.urlopen(urllib.request.Request(URL + path, data=data, headers=headers, method=method)) as r:
            return r.status

    with ThreadPoolExecutor(16) as pool:
        codes = list(pool.map(call, range(120)))
    check(all(c in (200, 201) for c in codes), "120 samtidiga anrop utan fel")

    # Båda frågar varandra i exakt samma ögonblick, många gånger
    def cookies_of(page):
        return "; ".join(f"{c['name']}={c['value']}" for c in page.context.cookies())

    pair = [(cookies_of(anna), "/api/friends/dan"), (cookies_of(dan), "/api/friends/anna")]

    def ask(args, method="POST"):
        cookie_header, path = args
        headers = {"Cookie": cookie_header, "Content-Type": "application/json"}
        data = b"{}" if method == "POST" else None
        with urllib.request.urlopen(urllib.request.Request(URL + path, data=data, headers=headers, method=method)) as r:
            return json.load(r)["friend_status"]

    with ThreadPoolExecutor(8) as pool:
        for _ in range(25):
            list(pool.map(ask, pair * 4))
            assert ask(pair[0]) == "friends", "båda har frågat men är inte vänner"
            list(pool.map(lambda i: ask(pair[i % 2], "DELETE" if i % 3 == 0 else "POST"), range(12)))
            ask(pair[0], "DELETE")
    check(True, "samtidiga förfrågningar och borttagningar ger inga fel")

    conn = sqlite3.connect(db_file)
    expected = [r[0] for r in conn.execute(
        "SELECT id FROM posts WHERE user_id = 1 OR user_id IN ("
        "  SELECT CASE WHEN from_id = 1 THEN to_id ELSE from_id END FROM friendships"
        "  WHERE accepted AND 1 IN (from_id, to_id)) ORDER BY created_at DESC, id DESC LIMIT 20")]
    conn.close()
    actual = [p["id"] for p in api(anna, "posts?feed=friends").json()]
    check(actual == expected, "minnet stämmer med databasen efteråt")

    anna.click("#logout")
    expect(anna.locator("#more-posts")).to_be_hidden()
    check(not errors, f"inga JavaScript-fel {errors}")
    browser.close()
    print("ALLT GICK BRA")
