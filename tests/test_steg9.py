"""Bottarna: 20 karaktärer med historia, tecknade ansikten och rätt tidsordning."""
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta, timezone

from playwright.sync_api import expect, sync_playwright

from common import PROJECT, SHOTS, URL, check, vimmel


def run(db_file, uploads, code, bots="1"):
    subprocess.run([sys.executable, "-c", code], check=True, cwd=PROJECT,
                   env={**os.environ, "VIMMEL_DB": str(db_file), "VIMMEL_UPLOADS": str(uploads),
                        "VIMMEL_BOTS": bots, "PYTHONDONTWRITEBYTECODE": "1"})


def existing(db_file, uploads):
    """En databas från förut: en riktig användare med ett inlägg, och ett upptaget botnamn."""
    run(db_file, uploads, """
import main as m
m.init_db()
with m.db() as c:
    h = m.hasher.hash('hemligt123')
    c.execute("INSERT INTO users (username,name,password_hash,interests) VALUES ('anna','Anna Ek',?,'Fika,Film')", (h,))
    c.execute("INSERT INTO users (username,name,password_hash) VALUES ('pimsol','Riktiga Pim',?)", (h,))
    c.execute("INSERT INTO posts (user_id,text) VALUES (1,'Annas inlägg från förut')")
""", bots="0")


with vimmel(seed=existing, bots=True) as (db_file, uploads), sync_playwright() as p:
    def query(sql, *values):
        conn = sqlite3.connect(db_file)
        rows = conn.execute(sql, values).fetchall()
        conn.close()
        return rows

    one = lambda sql, *values: query(sql, *values)[0][0]
    check(one("SELECT COUNT(*) FROM users WHERE is_bot") == 20, "20 bottar skapas i en databas som redan finns")
    before = [one(f"SELECT COUNT(*) FROM {t}") for t in ("users", "posts", "comments", "friendships", "stories")]
    run(db_file, uploads, "import main as m\nm.init_db()\nwith m.db() as c: m.bots.create(c, m.UPLOADS, m.hasher)")
    after = [one(f"SELECT COUNT(*) FROM {t}") for t in ("users", "posts", "comments", "friendships", "stories")]
    check(before == after, f"nästa serverstart skapar inget nytt (användare, inlägg, ... {after})")
    check(one("SELECT username FROM users WHERE name='Pim Solberg'") == "pimsol_", "upptaget användarnamn hanteras")
    check(one("SELECT name FROM users WHERE username='pimsol'") == "Riktiga Pim", "befintligt konto orört")

    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    for table in ("posts", "comments", "additions", "stories"):
        assert one(f"SELECT COUNT(*) FROM {table} WHERE created_at > ?", now) == 0, table
    check(True, "inget i historien ligger i framtiden")
    check(one("SELECT COUNT(*) FROM comments c JOIN posts p ON p.id=c.post_id WHERE c.created_at < p.created_at") == 0
          and one("SELECT COUNT(*) FROM comments a JOIN comments b ON b.id=a.parent_id "
                  "WHERE a.created_at < b.created_at OR a.post_id != b.post_id") == 0,
          "kommentarer och svar kommer efter det de svarar på")
    check(one("SELECT MAX(LENGTH(bio)) FROM users") <= 300 and one("SELECT MAX(LENGTH(mood)) FROM users") <= 60
          and one("SELECT MAX(LENGTH(text)) FROM stories") <= 200
          and one("SELECT MAX(LENGTH(text)) FROM comments") <= 1000, "alla texter inom gränserna")
    allowed = {"Mat", "Fika", "Gaming", "Träning", "Musik", "Film", "Djur", "Resor", "Mode", "Böcker", "Foto",
               "Natur", "Teknik", "Politik"}
    check(all(set(i.split(",")) <= allowed for (i,) in query("SELECT interests FROM users WHERE is_bot")),
          "bara intressen från listan")

    browser = p.chromium.launch(channel="msedge", headless=True)
    errors = []

    def new_page():
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: (errors.append("dialog: " + d.message), d.dismiss()))
        page.goto(URL)
        return page

    def sign_in(username, name=None):
        page = new_page()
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

    anna = sign_in("anna")
    get = lambda path: anna.request.get(URL + "/api/" + path).json()

    total = one("SELECT COUNT(*) FROM posts")
    everything, cursor = [], ""
    while len(everything) < total:
        page_of = get(f"posts?feed=all{cursor}")
        everything += page_of[:total - len(everything)]
        cursor = f"&before={page_of[-1]['id']}"
    times = [post["created_at"] for post in everything]
    check(len(everything) == total == len({post["id"] for post in everything}) and total > 20,
          f"alla {total} inlägg finns, utan dubletter över sidorna")
    check(times == sorted(times, reverse=True), "nyast först efter tid")
    check(everything[0]["text"] == "Annas inlägg från förut", "det nyaste (Annas) överst, trots äldre id")
    profile = get("users/vanjastorm")
    seen_keys = set()
    for blob in [everything[1]["user"], profile, get("search?q=storm")[0], get("suggestions")[0]]:
        seen_keys |= set(blob)
    check("is_bot" not in seen_keys and "password_hash" not in seen_keys, "inget avslöjar vem som är bot")
    check(anna.request.post(URL + "/api/login", data={"username": "vanjastorm", "password": "hemligt123"}).status
          == 401, "man kan inte logga in som en bot")
    anna.request.post(URL + "/api/login", data={"username": "anna", "password": "hemligt123"})

    images = [post["image"] for post in everything if post["image"]]
    images += [a["image"] for post in everything for a in post["additions"] if a["image"]]
    sizes = anna.evaluate("""async (urls) => Promise.all(urls.map(async (url) => {
      const img = new Image(); img.src = url; await img.decode(); return img.naturalWidth; }))""", images)
    check(len(images) >= 7 and all(w == 800 for w in sizes), f"alla {len(images)} ritade bilder går att visa")

    anna.reload()
    expect(anna.locator(".dock-handle .badge")).to_have_text("3")
    anna.hover(".dock-handle")
    anna.click("#dock [data-panel=notifications]")
    requests = anna.locator("#request-list .request strong")
    check(sorted(requests.all_text_contents()) == ["Majvor Öhman", "Pim Solberg", "Vanja Storm"],
          "tre bottar har skickat vänförfrågan")
    anna.locator("#request-list .request", has_text="Majvor").get_by_role("button", name="Acceptera").click()
    expect(requests).to_have_count(2)
    anna.click("#drawer-close")
    expect(anna.locator("#posts .post", has_text="INTE längre varandra")).to_have_count(1)
    check(True, "accepterad bot syns i vänflödet")

    anna.click("#tab-explore")
    expect(anna.locator("#posts .post")).to_have_count(20)
    expect(anna.locator("#stories .story")).to_have_count(8)
    anna.screenshot(path=SHOTS / "28-upptack-bottar.png")
    thread = anna.locator("#posts .post", has_text="Aldrig mer att jag litar")
    for _ in range(8):
        if thread.count():
            break
        anna.locator("#more-posts").scroll_into_view_if_needed()
        anna.wait_for_timeout(700)
    thread.get_by_role("button", name="kommentar").click()
    expect(thread.locator(".comment")).to_have_count(6)
    thread.scroll_into_view_if_needed()
    thread.screenshot(path=SHOTS / "29-drama.png")

    anna.goto(URL + "/#/u/tvivel")
    expect(anna.locator("#profile-name")).to_have_text("Harriet Tvivel")
    add = anna.locator("#profile-friendship").get_by_role("button", name="➕ Lägg till vän")
    add.click()
    expect(anna.locator("#profile-friendship")).to_contain_text("Vänförfrågan skickad")
    check(True, "en bot svarar inte direkt på en vänförfrågan (se test_steg10)")
    expect(anna.locator("#profile-avatar img")).to_have_js_property("naturalWidth", 100)
    anna.screenshot(path=SHOTS / "30-profil-bot.png")

    urls = anna.evaluate("""(names) => names.map((n) => faceUrl(n))""",
                         [u for (u,) in query("SELECT username FROM users")])
    check(len(set(urls)) == len(urls), "alla får olika ansikten")
    check(anna.evaluate("() => faceUrl('vanjastorm') === faceUrl('vanjastorm')"), "och samma varje gång")
    mine = anna.locator("#me-avatar img").get_attribute("src")
    check(mine.startswith("data:image/svg+xml"), "även en människa utan bild får ett tecknat ansikte")
    anna.evaluate("""(rows) => {
      document.body.replaceChildren(...rows.map(([username, name]) => {
        const box = document.createElement('div');
        box.style.cssText = 'display:inline-block;width:120px;text-align:center;margin:8px;font:13px sans-serif';
        const img = new Image(96, 96); img.src = faceUrl(username); img.style.borderRadius = '50%';
        box.append(img, document.createElement('br'), name); return box; }));
    }""", [list(r) for r in query("SELECT username, name FROM users")])
    anna.wait_for_timeout(400)
    anna.screenshot(path=SHOTS / "31-ansikten.png")

    ny = sign_in("nykomling", "Ny Komling")
    expect(ny.locator(".dock-handle .badge")).to_have_text("3")
    expect(ny.locator("#suggestion-list .suggestion")).to_have_count(5)
    ny.click("#tab-explore")
    expect(ny.locator("#posts .post")).to_have_count(20)
    check(True, "ett nytt konto får tre förfrågningar, förslag och ett fullt Upptäck")
    circle = ny.locator("#stories .story", has_text="Vanja Storm")
    circle.click()
    expect(ny.locator("#viewer-text")).to_have_text("känner saker.")
    ny.keyboard.press("Escape")
    expect(circle).to_have_class("story seen")
    check(not errors, f"inga JavaScript-fel {errors}")
    browser.close()
    print("ALLT GICK BRA")
