"""Aviseringar, och att reaktioner, kommentarer och vänner uppdateras utan att man laddar om sidan."""
import os
import sqlite3
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright

from common import PROJECT, SHOTS, URL, check, vimmel


def people(db_file, uploads):
    """Anna, Bo och Cia. Anna och Bo är vänner. Anna har ett inlägg och Bo ett."""
    code = """
import main as m
m.init_db()
with m.db() as c:
    h = m.hasher.hash('hemligt123')
    for u, n in [('anna','Anna Ek'), ('bo','Bo Berg'), ('cia','Cia Dal'), ('dan','Dan <b>Fet</b>')]:
        c.execute('INSERT INTO users (username,name,password_hash) VALUES (?,?,?)', (u, n, h))
    c.execute('INSERT INTO friendships (from_id,to_id,accepted) VALUES (1,2,1)')
    c.execute("INSERT INTO posts (user_id,text,extend) VALUES (1,'Annas inlägg','all')")
    c.execute("INSERT INTO posts (user_id,text) VALUES (2,'Bos inlägg')")
"""
    subprocess.run([sys.executable, "-c", code], check=True, cwd=PROJECT,
                   env={**os.environ, "VIMMEL_DB": str(db_file), "VIMMEL_UPLOADS": str(uploads),
                        "VIMMEL_BOTS": "0", "PYTHONDONTWRITEBYTECODE": "1"})


# Räknar plingen i stället för att låta
FAKE_SOUND = """
window.pings = 0;
window.AudioContext = class {
  state = 'running'; currentTime = 0; destination = {};
  createOscillator() { return { frequency: {}, connect: (x) => x, start: () => window.pings++, stop() {} }; }
  createGain() { return { gain: { setValueAtTime() {}, exponentialRampToValueAtTime() {} }, connect() {} }; }
};
"""
SOON = 12000  # sidan frågar var femte sekund

with vimmel(seed=people) as (db_file, uploads), sync_playwright() as p:
    def one(sql, *values):
        conn = sqlite3.connect(db_file, timeout=10)
        value = conn.execute(sql, values).fetchone()[0]
        conn.close()
        return value

    browser = p.chromium.launch(channel="msedge", headless=True)
    errors = []

    def sign_in(username):
        page = browser.new_context(viewport={"width": 1280, "height": 900}).new_page()
        page.add_init_script(FAKE_SOUND)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.goto(URL)
        form = page.locator("#login-form")
        form.locator("[name=username]").fill(username)
        form.locator("[name=password]").fill("hemligt123")
        form.locator("button").click()
        expect(page.locator("#app")).to_be_visible()
        return page

    def call(page, path, data=None, form=None, method="POST"):
        response = page.request.fetch(URL + "/api/" + path, method=method, data=data, form=form)
        assert response.ok, (path, response.status, response.text())
        return response.json()

    anna, bo, cia = sign_in("anna"), sign_in("bo"), sign_in("cia")
    get = lambda page, path: page.request.get(URL + "/api/" + path).json()
    mine = anna.locator("#posts .post", has_text="Annas inlägg")
    badge, toast = anna.locator(".dock-handle .badge"), anna.locator("#toast")
    expect(mine).to_have_count(1)
    expect(badge).to_be_hidden()

    # Reaktioner: siffran, rutan, plinget och kortet
    with anna.expect_response(lambda r: "/api/live" in r.url):
        pass
    call(bo, "posts/1/reaction", {"emoji": "😂"})
    expect(toast).to_have_text("Bo Berg reagerade 😂 på ditt inlägg", timeout=SOON)
    expect(badge).to_have_text("1")
    expect(mine.get_by_role("button", name="😂 1")).to_be_visible()
    expect(mine.locator(".friend-reactions")).to_contain_text("Din vän Bo Berg har reagerat")
    check(anna.evaluate("pings") == 2, "en reaktion syns direkt, med siffra, ruta och pling (två toner)")
    anna.screenshot(path=SHOTS / "42-ruta.png")
    call(cia, "posts/1/reaction", {"emoji": "🔥"})
    expect(toast).to_have_text("Cia Dal och Bo Berg reagerade 🔥😂 på ditt inlägg", timeout=SOON)
    expect(badge).to_have_text("1")
    check(True, "reaktioner på samma inlägg samlas i en avisering")
    call(cia, "posts/1/reaction", {"emoji": None})
    expect(mine.get_by_role("button", name="🔥", exact=True)).to_have_text("🔥", timeout=SOON)
    check(len(get(anna, "notifications")[0]["users"]) == 1, "en ångrad reaktion försvinner även ur aviseringen")

    # Kommentarer medan man själv skriver
    mine.locator(".comment-toggle").click()
    form = mine.locator(".comments > .comment-form input[name=text]")
    form.fill("Det här håller jag på att skr")
    call(bo, "posts/1/comments", form={"text": "Hej Anna!"})
    expect(mine.locator(".comment-text")).to_have_text(["Hej Anna!"], timeout=SOON)
    expect(mine.locator(".comment.fresh")).to_have_count(1)
    expect(mine.locator(".comment-toggle")).to_have_text("💬 1 kommentar")
    check(form.input_value() == "Det här håller jag på att skr" and form.evaluate("e => e === document.activeElement"),
          "nya kommentarer dyker upp, och det man skriver ligger kvar")
    expect(toast).to_have_text("Bo Berg kommenterade ditt inlägg")
    form.press("Enter")
    expect(mine.locator(".comment-text")).to_have_count(2)
    with anna.expect_response(lambda r: "/api/live" in r.url):
        pass
    anna.wait_for_timeout(300)
    check(mine.locator(".comment-text").count() == 2 and mine.locator(".comment.fresh").count() == 1,
          "den egna kommentaren visas en gång och lyser inte")

    # Svar i tråden, ändringar och borttagning
    first = mine.locator(".thread").first
    first.get_by_role("button", name="Svara").click()
    reply = first.locator(".comment-form input[name=text]")
    reply.fill("Halvskrivet svar")
    own = one("SELECT id FROM comments WHERE user_id = 1")
    answer = call(bo, "posts/1/comments", form={"text": "Svar till Anna", "parent_id": str(own)})["id"]
    extra = call(bo, "posts/1/comments", form={"text": "@anna kolla här", "parent_id": "1"})["id"]
    call(bo, f"comments/{own}/reaction", {"emoji": "❤️"})
    call(bo, "comments/1", form={"text": "Hej Anna, ändrat"}, method="PUT")
    expect(mine.locator(".comment-text")).to_have_text(
        ["Hej Anna, ändrat", "@anna kolla här", "Det här håller jag på att skr", "Svar till Anna"], timeout=SOON)
    expect(mine.locator(f'.comment[data-comment="{own}"]').get_by_role("button", name="❤️ 1")).to_be_visible()
    expect(mine.locator(".comment-toggle")).to_have_text("💬 4 kommentarer")
    check(reply.input_value() == "Halvskrivet svar", "svar, ändringar och reaktioner i trådarna kommer in, formuläret är kvar")
    expect(toast).to_contain_text("(och ")
    call(bo, f"comments/{extra}", method="DELETE")
    expect(mine.locator(".comment-text")).to_have_count(3, timeout=SOON)
    check(True, "en borttagen kommentar försvinner")
    call(bo, "posts/1/additions", form={"text": "Jag bygger vidare"})
    expect(mine.locator(".addition .post-text")).to_have_text("Jag bygger vidare", timeout=SOON)
    expect(toast).to_have_text("Bo Berg byggde vidare på ditt inlägg")
    check(True, "tillägg dyker upp")

    # Listan
    kinds = [(n["kind"], n["comment_id"]) for n in get(anna, "notifications")]
    check(kinds == [("addition", None), ("reaction", own), ("reply", answer), ("comment", 1), ("reaction", None)],
          "rätt aviseringar i rätt ordning, och inte om det man gör själv")
    expect(badge).to_have_text("5")
    anna.hover(".dock-handle")
    anna.click("#dock [data-panel=notifications]")
    rows = anna.locator("#notice-list .notice")
    expect(rows).to_have_count(5)
    expect(anna.locator(".notice.unread")).to_have_count(5)
    expect(badge).to_be_hidden()
    anna.wait_for_timeout(300)
    anna.screenshot(path=SHOTS / "43-aviseringar.png")
    check(one("SELECT COUNT(*) FROM notifications WHERE user_id = 1 AND NOT seen") == 0, "när man öppnat listan är allt läst")
    call(cia, "posts/1/reaction", {"emoji": "❤️"})
    expect(rows.first).to_contain_text("Cia Dal och Bo Berg reagerade", timeout=SOON)
    expect(anna.locator(".notice.unread")).to_have_count(1)
    expect(badge).to_be_hidden()
    check(rows.count() == 5, "är listan öppen fylls den på, och samma inlägg får inte två rader")

    # Klick öppnar inlägget i en ruta
    rows.filter(has_text="svarade dig").click()
    dialog = anna.locator("#post-dialog")
    expect(dialog.locator(".comment-text")).to_have_count(3)
    expect(dialog.locator(f'.comment[data-comment="{answer}"]')).to_be_in_viewport()
    expect(dialog.locator(f'.comment[data-comment="{answer}"].fresh')).to_have_count(1)
    expect(anna.locator("#drawer")).to_be_hidden()
    anna.screenshot(path=SHOTS / "44-inlagget-i-ruta.png")
    call(bo, "posts/1/comments", form={"text": "Ser du det här i rutan?"})
    expect(dialog.locator(".comment-text")).to_have_count(4, timeout=SOON)
    expect(dialog.locator("#toast")).to_be_visible()
    anna.screenshot(path=SHOTS / "45-ruta-i-ruta.png")
    check(True, "inlägget öppnas i en ruta vid rätt kommentar, och uppdateras även där")
    dialog.locator("#toast").click()
    expect(dialog.locator(".comment.fresh", has_text="Ser du det här")).to_be_in_viewport()
    dialog.get_by_role("button", name="Stäng", exact=True).first.click()
    expect(dialog).to_be_hidden()
    expect(dialog.locator(".post")).to_have_count(0)
    check(reply.input_value() == "Halvskrivet svar", "flödet är kvar som man lämnade det")

    # Ändra och ta bort i rutan slår igenom i flödet
    anna.evaluate("openPost(1)")
    dialog.get_by_role("button", name="Ändra inlägget").click()
    anna.fill("#edit-form textarea", "Annas ändrade inlägg")
    anna.locator("#edit-form").get_by_role("button", name="Spara").click()
    expect(anna.locator("#posts .post", has_text="Annas ändrade inlägg")).to_have_count(1)
    expect(dialog.locator(".post", has_text="Annas ändrade inlägg")).to_have_count(1)
    dialog.locator(".person").first.click()
    expect(dialog).to_be_hidden()
    expect(anna.locator("#profile-name")).to_have_text("Bo Berg")
    check(True, "ändringar i rutan syns i flödet, och länkar i den fungerar")

    # Vänner: sidan uppdateras när någon svarar eller tar bort en
    anna.goto(URL + "/#/u/cia")
    anna.locator("#profile-friendship").get_by_role("button", name="➕ Lägg till vän").click()
    expect(anna.locator("#profile-friendship")).to_contain_text("Vänförfrågan skickad")
    expect(cia.locator("#toast")).to_have_text("Anna Ek vill bli din vän", timeout=SOON)
    expect(cia.locator(".dock-handle .badge")).to_have_text("1")
    call(cia, "friends/anna", {})
    expect(anna.locator("#profile-friendship")).to_contain_text("✓ Vänner", timeout=SOON)
    expect(toast).to_have_text("Cia Dal sa ja till din vänförfrågan")
    check(True, "vänförfrågan och svaret syns av sig själva")
    call(cia, "friends/anna", method="DELETE")
    expect(anna.locator("#profile-friendship").get_by_role("button", name="➕ Lägg till vän")).to_be_visible(timeout=SOON)
    check(get(anna, "notifications")[0]["kind"] == "friend", "blir man borttagen kommer ingen avisering")
    expect(cia.locator(".dock-handle .badge")).to_be_hidden(timeout=SOON)

    # Ljudet går att stänga av, och det sparas
    anna.goto(URL + "/#/")
    anna.hover(".dock-handle")
    anna.click("#dock [data-panel=notifications]")
    anna.click("#sound-toggle")
    expect(anna.locator("#sound-toggle")).to_have_text("🔇 Ljud av")
    anna.click("#drawer-close")
    anna.reload()
    expect(anna.locator("#sound-toggle")).to_have_text("🔇 Ljud av")
    expect(mine).to_have_count(0)  # texten är ändrad
    with anna.expect_response(lambda r: "/api/live" in r.url):
        pass
    anna.mouse.click(5, 5)
    anna.evaluate("window.pings = 0")
    dan = sign_in("dan")
    call(dan, "posts/1/comments", form={"text": "<img src=x onerror=alert(1)>"})
    expect(toast).to_have_text("Dan <b>Fet</b> kommenterade ditt inlägg", timeout=SOON)
    check(anna.evaluate("pings") == 0, "avstängt ljud är tyst men rutan kommer, och HTML visas som text")
    expect(toast).to_be_hidden(timeout=8000)

    # Behörighet, konstiga värden och städning
    other = browser.new_context().request
    check([other.get(URL + "/api/" + path).status for path in ("live", "notifications", "posts/1")] == [401] * 3,
          "utloggad får inget")
    check(anna.request.get(URL + "/api/live?posts=1,x,,-3,99999999999999999999&comments=1&profile=finnsinte").status == 200
          and anna.request.get(URL + "/api/posts/999").status == 404, "konstiga frågor går inte sönder")
    check({n["users"][0]["username"] for n in get(bo, "notifications")} == {"anna"}
          if get(bo, "notifications") else True, "man ser bara sina egna")
    call(dan, "notifications/seen", {"upto": 10 ** 9})
    check(one("SELECT COUNT(*) FROM notifications WHERE user_id = 1 AND NOT seen") == 1, "och kan inte markera andras som lästa")
    call(anna, "posts/1", method="DELETE")
    check(one("SELECT COUNT(*) FROM notifications WHERE post_id = 1") == 0, "ett borttaget inlägg tar med sig sina aviseringar")

    # Logga ut: inget blir kvar till nästa person
    cia.click("#logout")
    expect(cia.locator("#auth")).to_be_visible()
    expect(cia.locator("#toast")).to_be_hidden()
    check(cia.locator("#notice-list .notice").count() == 0, "utloggning tömmer listan")
    check(not errors, f"inga JavaScript-fel {errors}")
    browser.close()

# Med bottar, femtio gånger fortare: allt droppar in utan att sidan laddas om
with vimmel(bots=True, live="0.02") as (db_file, uploads), sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    errors = []
    page = browser.new_context(viewport={"width": 1280, "height": 900}).new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(URL)
    page.click("#tab-register")
    form = page.locator("#register-form")
    form.locator("[name=name]").fill("Eva Ny")
    form.locator("[name=username]").fill("eva")
    form.locator("[name=password]").fill("hemligt123")
    form.locator("button").click()
    expect(page.locator("#app")).to_be_visible()
    page.fill("#post-form textarea", "Min katt åt upp pizzan")
    page.locator("#post-form").get_by_role("button", name="Publicera").click()
    mine = page.locator("#posts .post", has_text="åt upp pizzan")
    mine.locator(".comment-toggle").click()
    expect(mine.locator(".comment").first).to_be_visible(timeout=20000)
    expect(mine.locator(".reaction", has_text="1").first).to_be_visible()
    expect(page.locator("#toast")).to_be_visible(timeout=SOON)
    check(True, "bottarnas reaktioner och kommentarer droppar in av sig själva")
    conn = sqlite3.connect(db_file)
    kinds = conn.execute("SELECT COUNT(*) FROM notifications n JOIN users u ON u.id = n.user_id WHERE u.is_bot").fetchone()
    conn.close()
    check(kinds[0] == 0, "bottar får inga aviseringar")
    check(not errors, f"inga JavaScript-fel {errors}")
    browser.close()
    print("ALLT GICK BRA")
