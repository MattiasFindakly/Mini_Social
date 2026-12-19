"""Privata meddelanden: skriva, läsa, förfrågningar, reagera, ta bort, och bottar som svarar och hör av sig."""
import os
import random
import sqlite3
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright

from bilder import png
from common import PROJECT, SHOTS, URL, check, temp_folder, vimmel

# ---------- Bottarna, utan webbläsare ----------

tmp = temp_folder()
os.environ.update(VIMMEL_DB=str(tmp / "regler.db"), VIMMEL_UPLOADS=str(tmp / "uploads"), VIMMEL_BOTS="1",
                  VIMMEL_LIVE="1", VIMMEL_DRAMA="0")
sys.path.insert(0, str(PROJECT))
import botlife as life  # noqa: E402
import bots  # noqa: E402
import chat  # noqa: E402
import main as m  # noqa: E402

random.seed(13)
m.init_db()
with m.db() as conn:
    conn.execute("INSERT INTO users (username, name, password_hash) VALUES ('bobo', 'Bo Berg', 'x')")
    bots.create(conn, m.UPLOADS, m.hasher)
    ids = {key: bot_id for bot_id, key in life.writers(conn)}
m.memory.load()
bo = {"id": 1, "username": "bobo", "name": "Bo Berg"}
user_of = {key: username for key, username, *_ in bots.BOTS}


def query(sql, *values):
    with m.db() as conn:
        return [tuple(row) for row in conn.execute(sql, values)]


def pass_time(seconds, step=1):
    for _ in range(int(seconds / step)):
        with m.db() as conn:
            list(life.run_plans(conn, step))


def send(key, text):
    return chat.send_message(user_of[key], text=text, image=None, user=bo)["id"]


def clear():
    with m.db() as conn:
        for table in ("bot_plans", "messages", "chat_ok"):
            conn.execute(f"DELETE FROM {table}")


from_bot = lambda key: [text for (text,) in query("SELECT text FROM messages WHERE from_id = ? ORDER BY id", ids[key])]

slots = {slot: options[0] for slot, options in bots.WORDS.items()}
for group in [life.CHAT, life.PHOTO, life.HELLO, life.WHY, life.SIDE, life.OPENERS, life.ABOUT_POST]:
    assert set(group) <= {*ids, "sv", "en"} and (set(ids) <= set(group) or {"sv", "en"} <= set(group)), group.keys()
    for options in group.values():
        for line in options:
            assert "{" not in line.format(du="Bo", den="Pim", citat="x", **slots), line
check(True, "alla mallar går att fylla i, och alla bottar har något att säga")

for key in ids:
    send(key, "Jag är så trött på skatten")
pass_time(70)
answered = [key for key in ids if from_bot(key)]
check(len(answered) == 20, "alla 20 svarar inom en dryg minut")
check(any("graf" in text or "kakan" in text for text in from_bot("tobbe")), f"om det man skrev: {from_bot('tobbe')[0]}")
check(all(read for (read,) in query("SELECT read_at FROM messages WHERE from_id = 1")), "och har läst meddelandet")

clear()
for text in ["Hej", "Är du där?", "Hallå!!"]:
    send("pim", text)
pass_time(40)
check(1 <= len(from_bot("pim")) <= 2, "flera meddelanden i rad får ett svar, inte tre")
clear()
for i in range(12):
    send("kevin", f"Jaha ja {i}")
    pass_time(60)
texts = from_bot("kevin")
check(all(a != b for a, b in zip(texts, texts[1:])), "samma svar kommer inte två gånger i rad")
check([life.find_topics(text) for text in ("Hej, hur mår du?", "Vad tycker du om skatten?", "Va?")]
      == [[life.TOPICS[name][1]] for name in ("mår", "pengar", "fråga")], "det viktigaste ordet bestämmer ämnet")

clear()
send("vanja", "Hej")
states = []
for _ in range(60):
    pass_time(1)
    with m.db() as conn:
        read = conn.execute("SELECT read_at IS NOT NULL FROM messages WHERE from_id = 1").fetchone()[0]
        states.append((read, ids["vanja"] in life.typing_to(conn, 1, 5), bool(from_bot("vanja"))))
    if from_bot("vanja"):
        break
order = [states.index(next(s for s in states if s[i])) for i in (0, 1, 2)]
check(order[0] <= order[1] < order[2], "först Sett, sedan skriver…, sedan svaret")

clear()
with m.db() as conn:
    for key in ("pim", "majvor", "vanja", "nellie"):
        life.do_befriend(conn, ids[key], 1)
m.memory.load()
m.create_post(text="Jag har målat om hela köket i orange och ångrar mig", image=None, extend="none", user=bo)
clear()
with m.db() as conn:
    for _ in range(30):
        life.whisper(conn, m.memory.circle(1), bo)
pass_time(60)
first = query("SELECT from_id, text FROM messages")
check(len(first) == 4 and {i for i, _ in first} == {ids[k] for k in ("pim", "majvor", "vanja", "nellie")},
      "vänner hör av sig själva, men tjatar inte innan man svarat")
check(any("Jag har målat om hela köket" in text for _, text in first), "ibland om det man lagt ut")

clear()
random.seed(3)
for _ in range(12):
    m.add_friend("dennishult", user=bo)
    pass_time(100)
    m.remove_friend("dennishult", user=bo)
    pass_time(170)
check({line.format(du="Bo") for line in life.HELLO["dennis"]} & set(from_bot("dennis")) and len(from_bot("dennis")) == 1,
      "ny vän säger hej (en gång, sedan väntar den på svar)")
clear()
with m.db() as conn:
    life.plan(conn, 500, "scene", who=ids["sture"], text="x", sorry=[ids["sture"], 1])
replies = 0
for _ in range(20):
    send("sture", "Vad har jag gjort?")
    pass_time(80)
replies = from_bot("sture")
check(4 <= len(replies) <= 16 and all(text in [line.format(du="Bo") for line in life.SULKY["sv"]] for text in replies),
      f"den som är sur svarar kort eller inte alls ({len(replies)} av 20)")

# ---------- I webbläsaren ----------


def people(db_file, uploads):
    """Anna och Bo är vänner, Cia känner ingen. Anna och Bo har redan 130 meddelanden."""
    code = """
import main as m
m.init_db()
with m.db() as c:
    h = m.hasher.hash('hemligt123')
    for u, n in [('anna','Anna Ek'), ('bo','Bo Berg'), ('cia','Cia <i>Dal</i>')]:
        c.execute('INSERT INTO users (username,name,password_hash) VALUES (?,?,?)', (u, n, h))
    c.execute('INSERT INTO friendships (from_id,to_id,accepted) VALUES (1,2,1)')
    for i in range(130):
        c.execute("INSERT INTO messages (from_id,to_id,text,read_at,created_at) VALUES (?,?,?,CURRENT_TIMESTAMP,datetime('now','-2 days'))",
                  (1 + i % 2, 2 - i % 2, f'Gammalt {i}'))
"""
    subprocess.run([sys.executable, "-c", code], check=True, cwd=PROJECT,
                   env={**os.environ, "VIMMEL_DB": str(db_file), "VIMMEL_UPLOADS": str(uploads),
                        "VIMMEL_BOTS": "0", "PYTHONDONTWRITEBYTECODE": "1"})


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
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.goto(URL)
        form = page.locator("#login-form")
        form.locator("[name=username]").fill(username)
        form.locator("[name=password]").fill("hemligt123")
        form.locator("button").click()
        expect(page.locator("#app")).to_be_visible()
        return page

    anna, bo, cia = sign_in("anna"), sign_in("bo"), sign_in("cia")
    texts = lambda page: page.locator("#chat-messages .message-bubble, #chat-messages .message-emoji")
    write = lambda page, text: (page.fill("#chat-form textarea", text), page.press("#chat-form textarea", "Enter"))

    # Från profilen till chatten
    anna.goto(URL + "/#/u/bo")
    anna.locator("#profile-friendship").get_by_text("💬 Meddelande").click()
    expect(texts(anna).last).to_have_text("Gammalt 129")
    expect(texts(anna)).to_have_count(50)
    expect(anna.locator("#chat-form textarea")).to_be_focused()
    expect(texts(anna).last).to_be_in_viewport()
    anna.locator("#chat-messages").evaluate("e => e.scrollTop = 0")
    expect(texts(anna)).to_have_count(100)
    expect(texts(anna).filter(has_text="Gammalt 80")).to_be_in_viewport()
    anna.locator("#chat-messages").evaluate("e => e.scrollTop = 0")
    expect(texts(anna)).to_have_count(130)
    anna.wait_for_timeout(2500)
    check(texts(anna).first.text_content() == "Gammalt 0" and texts(anna).count() == 130, "äldre hämtas när man scrollar upp, vyn hoppar inte")

    write(anna, "Hej Bo!\n\n<b>Hur är det?</b>")
    expect(texts(anna).last).to_have_text("Hej Bo!\n\n<b>Hur är det?</b>")
    expect(texts(anna).last).to_be_in_viewport()
    expect(bo.locator("#toast")).to_contain_text("Anna Ek: Hej Bo!", timeout=12000)
    expect(bo.locator(".dock-handle .badge")).to_have_text("1")
    expect(bo.locator("#chat-tab .badge")).to_have_text("1")
    check(anna.locator(".chat-seen").count() == 0, "ett nytt meddelande syns hos båda, med ruta och siffra")
    bo.locator("#toast").click()
    expect(texts(bo).last).to_have_text("Hej Bo!\n\n<b>Hur är det?</b>")
    expect(bo.locator(".dock-handle .badge")).to_be_hidden()
    expect(anna.locator(".chat-seen")).to_have_text("Sett", timeout=5000)
    check(True, "Sett syns när den andra har läst")

    bo.locator("#chat-form textarea").press_sequentially("Bara bra", delay=30)
    expect(anna.locator(".message.typing")).to_have_text("Bo skriver…", timeout=5000)
    expect(anna.locator("#chat-list .chat-last")).to_have_text("skriver…")
    bo.press("#chat-form textarea", "Enter")
    expect(texts(anna).last).to_have_text("Bara bra", timeout=5000)
    expect(anna.locator(".message.typing")).to_have_count(0)
    expect(anna.locator("#toast")).to_be_hidden()
    check(True, "skriver… syns, och svaret kommer utan ruta när chatten är öppen")

    # Emojis, bild, reaktion, borttagning
    bo.click("#chat-emoji")
    bo.locator("#chat-emojis button", has_text="🎉").click()
    bo.click("#chat-emoji")
    bo.press("#chat-form textarea", "Enter")
    expect(anna.locator(".message-emoji")).to_have_text("🎉", timeout=5000)
    anna.set_input_files("#chat-form input[type=file]", {"name": "b.png", "mimeType": "image/png", "buffer": png(300, 200)})
    anna.locator("#chat-form").get_by_role("button", name="Skicka").click()
    expect(bo.locator(".message-image")).to_have_js_property("naturalWidth", 300, timeout=5000)
    picture = bo.locator(".message", has=bo.locator(".message-image"))
    picture.hover()
    picture.get_by_role("button", name="Reagera med 🔥").click()
    expect(anna.locator(".message-reactions")).to_have_text("🔥", timeout=5000)
    anna.mouse.move(5, 5)
    anna.wait_for_timeout(300)
    anna.screenshot(path=SHOTS / "52-chatt.png")
    check(picture.get_by_role("button", name="Ta bort meddelandet").count() == 0, "man kan reagera men inte ta bort andras")
    file_name = one("SELECT image FROM messages WHERE image IS NOT NULL")
    mine = anna.locator(".message", has=anna.locator(".message-image"))
    mine.hover()
    mine.get_by_role("button", name="Ta bort meddelandet").click()
    expect(bo.locator(".message-bubble.deleted")).to_have_text("Meddelandet är borttaget", timeout=5000)
    expect(anna.locator(".message-reactions")).to_have_count(0)
    check(not (uploads / file_name).exists(), "borttaget hos båda, och bilden raderas")

    # Utkast, och en halvskriven text rörs inte av uppdateringar
    anna.fill("#chat-form textarea", "Halvskrivet")
    write(bo, "Något nytt")
    expect(texts(anna).last).to_have_text("Något nytt", timeout=5000)
    anna.click("#home-link")
    expect(anna.locator("#posts")).to_be_attached()
    anna.hover(".dock-handle")
    anna.click("#chat-tab")
    expect(anna.locator("#chat-empty")).to_be_visible()
    anna.locator("#chat-list .chat-row").click()
    expect(anna.locator("#chat-form textarea")).to_have_value("Halvskrivet")
    check(True, "det man skriver ligger kvar, även om man går därifrån")

    # Förfrågan från någon man inte är vän med
    cia.goto(URL + "/#/m/anna")
    expect(cia.locator("#chat-messages")).to_contain_text("Säg hej till Anna Ek!")
    write(cia, "Hej, känner vi varandra?")
    expect(texts(cia)).to_have_count(1)
    row = anna.locator("#chat-requests .chat-row")
    expect(row).to_contain_text("Cia <i>Dal</i>", timeout=5000)
    expect(anna.locator("#chat-list .chat-row")).to_have_count(1)
    row.click()
    expect(anna.locator("#chat-request")).to_be_visible()
    anna.screenshot(path=SHOTS / "53-forfragan.png")
    anna.wait_for_timeout(2500)
    check(cia.locator(".chat-seen").count() == 0, "den som frågar ser inte att man har läst")
    anna.click("#chat-decline")
    expect(anna.locator("#chat-requests .chat-row")).to_have_count(0)
    expect(texts(cia)).to_have_count(1)
    write(cia, "Hallå?")
    expect(row).to_contain_text("Hallå?", timeout=5000)
    row.click()
    expect(texts(anna)).to_have_text(["Hallå?"])
    anna.click("#chat-accept")
    expect(anna.locator("#chat-request")).to_be_hidden()
    expect(anna.locator("#chat-list .chat-row")).to_have_count(2)
    expect(cia.locator(".chat-seen")).to_be_visible(timeout=5000)
    check(True, "en förfrågan går att ta bort och att godkänna")

    # Behörighet
    secret = one("SELECT id FROM messages WHERE text = 'Bara bra'")
    api = lambda page, method, path, **data: page.request.fetch(URL + "/api/" + path, method=method, **data).status
    check([api(cia, "DELETE", f"messages/{secret}"), api(cia, "POST", f"messages/{secret}/reaction", data={"emoji": "🔥"}),
           api(anna, "DELETE", f"messages/{secret}"), api(bo, "POST", f"messages/{secret}/reaction", data={"emoji": "x"}),
           api(cia, "POST", "chats/cia", form={"text": "jag"}), api(cia, "POST", "chats/anna", form={"text": "  "}),
           api(cia, "POST", "chats/ingen", form={"text": "x"}), api(anna, "DELETE", "chats/bo"),
           browser.new_context().request.get(URL + "/api/chats").status]
          == [404, 404, 403, 400, 400, 400, 404, 400, 401], "andras meddelanden går inte att nå, och fel nekas")
    other = cia.request.get(URL + "/api/chats?open=bo").json()["open"]
    check(other["messages"] == [], "Cia ser inget av Annas och Bos chatt")
    cia.goto(URL + "/#/m/finnsinte")
    expect(cia.locator("#chat-empty")).to_have_text("Användaren finns inte")
    anna.click("#logout")
    expect(anna.locator("#auth")).to_be_visible()
    check(anna.locator(".message, .chat-row").count() == 0, "utloggning tömmer chatten")
    check(not errors, f"inga JavaScript-fel {errors}")
    browser.close()

with vimmel(bots=True, live="0.1") as (db_file, uploads), sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    errors = []
    page = browser.new_context(viewport={"width": 1280, "height": 900}, color_scheme="dark").new_page()
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(URL)
    page.click("#tab-register")
    form = page.locator("#register-form")
    form.locator("[name=name]").fill("Eva Ny")
    form.locator("[name=username]").fill("eva")
    form.locator("[name=password]").fill("hemligt123")
    form.locator("button").click()
    expect(page.locator("#app")).to_be_visible()
    page.goto(URL + "/#/m/pimsol")
    expect(page.locator("#chat-view")).to_be_visible()
    page.fill("#chat-form textarea", "Hej Pim, hur är läget?")
    page.press("#chat-form textarea", "Enter")
    expect(page.locator(".message:not(.mine):not(.typing)").first).to_be_visible(timeout=20000)
    page.wait_for_timeout(500)
    page.screenshot(path=SHOTS / "54-chatt-bot.png")
    check(not errors, f"en bot svarar i chatten, inga JavaScript-fel {errors}")
    browser.close()
    print("ALLT GICK BRA")
