"""Testanvändarna: läggs till och tas bort medan servern är igång, och bottarna syns fortfarande mest."""
import os
import sqlite3
import subprocess
import sys
import time

from playwright.sync_api import expect, sync_playwright

from common import PROJECT, SHOTS, URL, check, vimmel

with vimmel(bots=True) as (db_file, uploads), sync_playwright() as p:
    def query(sql, *values):
        conn = sqlite3.connect(db_file, timeout=10)
        rows = conn.execute(sql, values).fetchall()
        conn.close()
        return rows

    def run(*args):
        result = subprocess.run([sys.executable, "testdata.py", *args], cwd=PROJECT, capture_output=True, encoding="utf-8",
                                env={**os.environ, "VIMMEL_DB": str(db_file), "VIMMEL_UPLOADS": str(uploads),
                                     "PYTHONIOENCODING": "utf-8"})
        return result.returncode, result.stdout + result.stderr

    browser = p.chromium.launch(channel="msedge", headless=True)
    errors = []
    page = browser.new_context(viewport={"width": 1280, "height": 900}).new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(URL)
    page.click("#tab-register")
    form = page.locator("#register-form")
    for field, value in [("name", "Eva Ny"), ("username", "eva"), ("password", "hemligt123")]:
        form.locator(f"[name={field}]").fill(value)
    form.locator("button").click()
    expect(page.locator("#app")).to_be_visible()
    get = lambda path: page.request.get(URL + "/api/" + path).json()
    tables = ("users", "posts", "comments", "friendships", "post_reactions", "stories", "notifications", "user_groups")
    counts = lambda: [query(f"SELECT COUNT(*) FROM {table}")[0][0] for table in tables]
    bot_names = {row[0] for row in query("SELECT username FROM users WHERE is_bot = 1")}
    top, before = [post["id"] for post in get("posts?feed=all")], counts()

    code, said = run()
    check(code == 0 and "1000 testanvändare" in said, said.strip())
    people = query("SELECT id, username, name, interests FROM users WHERE is_bot = 2")
    posts = query("SELECT COUNT(*), COUNT(DISTINCT user_id), MAX(created_at) < datetime('now', '-9 days') FROM posts "
                  "WHERE user_id IN (SELECT id FROM users WHERE is_bot = 2)")[0]
    friends = query("SELECT COUNT(*) FROM users u WHERE is_bot = 2 AND NOT EXISTS "
                    "(SELECT 1 FROM friendships WHERE u.id IN (from_id, to_id))")[0][0]
    check(len(people) == 1000 and all(person[3] for person in people) and posts[1:] == (1000, 1) and friends == 0,
          f"alla har intressen, vänner och gamla inlägg ({posts[0]} inlägg)")
    check(not {name for _, _, name, _ in people} & {row[0] for row in query("SELECT name FROM users WHERE is_bot < 2")},
          "ingen heter som en bot")
    check([post["id"] for post in get("posts?feed=all")] == top, "Upptäck visar samma inlägg som förut överst")
    check({user["username"] for user in get("suggestions")} <= bot_names, "bottarna föreslås först")
    check("pimsol" in [user["username"] for user in get("search?q=i")][:20] or len(get("search?q=pim")) >= 1, "och hittas i sökningen")
    code, said = run("200")
    check(code != 0 and "finns redan 1000" in said and counts()[0] == before[0] + 1000, "en gång till lägger inte till dubbelt")

    # En testanvändare: profil, vän, chatt
    username = people[500][1]
    page.request.put(URL + "/api/tempo", data={"tempo": "livligt"})
    page.goto(f"{URL}/#/u/{username}")
    expect(page.locator("#profile-name")).to_have_text(people[500][2])
    expect(page.locator("#profile-posts .post").first).to_be_visible()
    expect(page.locator("#friend-list > *").first).to_be_visible()
    page.screenshot(path=SHOTS / "65-testanvandare.png")
    check(len(get(f"users/{username}")["friends"]) >= 2, "servern som var igång känner till dem direkt")
    page.request.post(f"{URL}/api/friends/{username}")
    page.request.post(f"{URL}/api/chats/{username}", multipart={"text": "Hej!"})
    page.wait_for_timeout(500)
    check(query("SELECT COUNT(*) FROM messages")[0][0] == 1, "de svarar inte i chatten")

    slow = {}
    for path in ["posts?feed=all", "posts?feed=friends", "suggestions", "search?q=a", "groups", f"users/{username}", "live"]:
        start = time.perf_counter()
        get(path)
        slow[path] = round((time.perf_counter() - start) * 1000)
    check(max(slow.values()) < 500, f"sidan är fortfarande snabb (ms): {slow}")

    start = time.perf_counter()
    code, said = run("bort")
    seconds = time.perf_counter() - start
    check(code == 0 and counts() == before and seconds < 20, f"{said.strip()} ({seconds:.1f} s)")
    leftovers = query("PRAGMA foreign_key_check")
    check(not leftovers and query("SELECT COUNT(*) FROM messages")[0][0] == 0, "inget skräp blir kvar")
    check(page.request.get(f"{URL}/api/users/{username}").status == 404 and len(get("suggestions")) == 5
          and [post["id"] for post in get("posts?feed=all")] == top, "och allt är som förut")
    check(run("struntprat")[0] != 0 and run("0")[0] != 0, "konstiga val förklarar hur man gör")
    check(not errors, f"inga JavaScript-fel {errors}")
    browser.close()
    print("ALLT GICK BRA")
