"""Grupper: öppna, sådana man måste fråga, och privata med inbjudan. Vem som ser vad, och bottarna i dem."""
import os
import random
import re
import subprocess
import sys

from fastapi import HTTPException
from playwright.sync_api import expect, sync_playwright

from common import PROJECT, SHOTS, URL, check, temp_folder, vimmel

tmp = temp_folder()
os.environ.update(VIMMEL_DB=str(tmp / "regler.db"), VIMMEL_UPLOADS=str(tmp / "uploads"), VIMMEL_BOTS="1",
                  VIMMEL_LIVE="1", VIMMEL_DRAMA="0")
sys.path.insert(0, str(PROJECT))
import bot_clock  # noqa: E402
import bot_groups as bg  # noqa: E402
import botlife as life  # noqa: E402
import bots  # noqa: E402
import groups as g  # noqa: E402
import main as m  # noqa: E402

random.seed(16)
m.init_db()
with m.db() as conn:
    conn.execute("INSERT INTO users (username, name, password_hash) VALUES ('bobo', 'Bo Berg', 'x')")
    bots.create(conn, m.UPLOADS, m.hasher)
    bg.create(conn)
    ids = {key: bot_id for bot_id, key in life.writers(conn)}
    for key in ("pim", "majvor", "tobbe"):
        life.do_befriend(conn, ids[key], 1)
m.memory.load()
bo = {"id": 1, "username": "bobo", "name": "Bo Berg"}


def query(sql, *values):
    with m.db() as conn:
        return [tuple(row) for row in conn.execute(sql, values)]


def refused(call, *args, **kwargs):
    """Felkoden man får, eller None om det gick."""
    try:
        call(*args, **kwargs)
    except HTTPException as error:
        return error.status_code


def pass_time(seconds):
    bot_clock.run_bot_plans()  # startar klockan
    for _ in range(seconds):
        bot_clock.last_bot_tick -= 1
        bot_clock.run_bot_plans()


slots = {slot: max(options, key=len) for slot, options in bots.WORDS.items()}
for name, icon, kind, owner, members, description, lines in bg.GROUPS:
    people = {owner, *members.split()}
    assert kind in g.KINDS and people <= set(ids) and len(name) <= 40 and len(description.format(**slots)) <= 300, name
    assert len(lines) >= 5 and len({line[1] for line in lines}) == len(lines), name
    for who, text, *options in lines:
        assert who in people and "{" not in text.format(**slots), (name, text)
        assert not options or (2 <= len(options[0]) <= 5 and all(len(o) <= 80 for o in options[0])), (name, text)
for lines in bg.IN_YOURS.values():
    assert all("{" not in line.format(grupp="X", **slots) for line in lines)
with m.db() as conn:
    bg.create(conn)
listed = g.list_groups(user=bo)
hidden_names = {name for name, _, kind, *_ in bg.GROUPS if kind == "private"}
kinds = [group["kind"] for group in listed]
check(len(hidden_names) == 2 and {group["name"] for group in listed} == {name for name, *_ in bg.GROUPS} - hidden_names
      and len(listed) == len(bg.GROUPS) - 2 and kinds.count("ask") == 5 and kinds.count("open") >= 20,
      "öppna grupper och sådana man måste fråga finns i listan, inlagda en enda gång, men inte de privata")

by_name = {name: group_id for name, group_id in query("SELECT name, id FROM user_groups")}
club, bikes, secret = by_name["Kattklubben"], by_name["Cykelrummet"], by_name["Majvors skvallerrum"]

# En databas från förra versionen får den nya gruppen och de nya sorterna, men inget läggs in två gånger
with m.db() as conn:
    conn.execute("DELETE FROM user_groups WHERE name = 'Avskaffa månen NU'")
    conn.execute("UPDATE user_groups SET private = (name = 'Cykelrummet'), ask = 0")
    conn.execute("UPDATE settings SET value = 'klart' WHERE key = 'bot_groups'")
    bg.create(conn)
    bg.create(conn)
m.memory.load()
check({(x["name"], x["kind"]) for x in g.list_groups(user=bo)} == {(x["name"], x["kind"]) for x in listed}
      and len(query("SELECT 1 FROM user_groups")) == len(bg.GROUPS), "en äldre databas uppgraderas rätt")
feed = lambda **k: [post["id"] for post in m.list_posts(user=bo, **k)]
group_posts = {i for (i,) in query("SELECT id FROM posts WHERE group_id IS NOT NULL")}
check(not group_posts & {*feed(feed="all"), *feed(feed="friends")}, "utan medlemskap syns gruppernas inlägg inte i flödena")
check(len(feed(group=club)) == 3, "men en öppen grupp går att läsa")
g.join_group(club, user=bo)
check(set(feed(group=club)) <= set(feed(feed="friends")) and not group_posts & set(feed(feed="all")),
      "som medlem syns de under Vänner, men inte i Upptäck")

# Bottarna håller sig till sina grupper
new = m.create_post(text="Min katt har tagit över soffan", image=None, extend="none", options=["Bra", "Rätt åt dig"],
                    group=club, user=bo)
pass_time(330)
members = {user for (user,) in query("SELECT user_id FROM group_members WHERE group_id = ?", club)}
active = {user for table in ("post_reactions", "comments", "poll_votes")
          for (user,) in query(f"SELECT user_id FROM {table} WHERE post_id = ?", new["id"])}
check(active and active <= members, f"bara medlemmar reagerar, kommenterar och röstar ({len(active)} stycken)")

# En grupp där man måste fråga
check(len(feed(group=bikes)) == 3, "en grupp där man måste fråga går att läsa utan att vara med")
check(refused(m.create_post, text="x", image=None, extend="none", group=bikes, user=bo) == 403, "men inte att skriva i")
answers = []
for _ in range(25):
    g.join_group(bikes, user=bo)
    pass_time(125)
    answers.append(g.get_group(bikes, user=bo)["status"])
    if answers[-1] == "member" and len(set(answers)) == 2:
        break
    g.leave_group(bikes, user=bo)
check({"none", "member"} == set(answers), "Sture säger oftast ja, ibland nej, och då kan man fråga igen")
check(query("SELECT COUNT(*) FROM notifications WHERE kind = 'group_ok' AND user_id = 1")[0][0] == 1, "man får veta att man är insläppt")

# En privat grupp: finns inte för en förrän en vän bjuder in
check([refused(call, secret, user=bo) for call in (g.get_group, g.join_group, g.leave_group, g.friends_to_invite)] == [404] * 4
      and refused(m.list_posts, group=secret, user=bo) == 404, "en privat grupp syns inte alls utan inbjudan")
invites = []
for _ in range(60):
    with m.db() as conn:
        bg.invite_viewer(conn, m.memory.circle(1), bo)
        bg.invite_viewer(conn, m.memory.circle(1), bo)
    waiting = [group for group in g.list_groups(user=bo) if group["status"] == "invited"]
    assert len(waiting) == 1, "en inbjudan i taget"
    invites.append(waiting[0]["id"])
    if invites[-1] == secret:
        break
    g.leave_group(invites[-1], user=bo)  # nej tack
check(invites[-1] == secret and len(set(invites)) == len(invites), f"botvänner bjuder in, men aldrig igen efter ett nej ({len(invites)})")
notices = [n for n in m.notifications(user=bo) if n["kind"] == "group_invite"]
check(len(notices) == 1 and notices[0]["group"]["id"] == secret and waiting[0]["invited_by"] == notices[0]["users"][0]["name"],
      f"man får en avisering om vem som bjudit in ({waiting[0]['invited_by']})")
check(not g.get_group(secret, user=bo)["can_see"] and refused(m.list_posts, group=secret, user=bo) == 403,
      "men ser inget i gruppen förrän man tackat ja")
check(g.join_group(secret, user=bo)["status"] == "member" and len(feed(group=secret)) == 3, "med en inbjudan kommer man in direkt")
m.create_post(text="HEMLIGHET i gruppen", image=None, extend="none", group=secret, user=bo)
hidden = m.create_post(text="HEMLIGHET två", image=None, extend="none", group=secret, user=bo)["id"]
m.create_comment(hidden, text="HEMLIGHET tre", parent_id=None, image=None, user=bo)
told = []
with m.db() as conn:
    for _ in range(60):
        told.append(life.gossip(conn, m.memory.circle(1), bo))
        life.whisper(conn, m.memory.circle(1), bo)
        conn.execute("DELETE FROM bot_plans WHERE kind = 'message' AND data NOT LIKE '%HEMLIG%'")
for post in filter(None, told):
    m.memory.add_post(*post)
leaks = query("SELECT text FROM posts WHERE text LIKE '%HEMLIG%' AND user_id != 1 AND group_id IS NULL")
check(not leaks and not query("SELECT 1 FROM bot_plans WHERE data LIKE '%HEMLIG%'"), "det man skriver i en grupp skvallras det inte om utanför")

# Din egen grupp
mine = g.create_group(g.Group(name="Bos gäng"), user=bo)["id"]
pass_time(420)
joined = g.get_group(mine, user=bo)
check(4 <= joined["members"] <= 8, f"bottar går med i din grupp ({joined['members'] - 1} stycken)")
closed = g.create_group(g.Group(name="Bos hemliga", kind="private"), user=bo)["id"]
pass_time(420)
alone = g.get_group(closed, user=bo)
check(alone["members"] == 1 and not alone["requests"], "till din privata kommer ingen av sig själv")
friends = {"pimsol", "majvoro", "tobbew"}
check({f["username"] for f in g.friends_to_invite(closed, user=bo)} == friends
      and refused(g.invite, closed, "sture" if query("SELECT 1 FROM users WHERE username = 'sture'") else
                  query("SELECT username FROM users WHERE id = ?", ids["sture"])[0][0], user=bo) == 403, "man bjuder in sina vänner, ingen annan")
g.invite(closed, "pimsol", user=bo)
g.take_back_invite(closed, "pimsol", user=bo)
pass_time(125)
check(g.get_group(closed, user=bo)["members"] == 1, "en inbjudan går att ångra")
for _ in range(12):  # någon gång säger de nej, då får man bjuda in igen
    for friend in g.friends_to_invite(closed, user=bo):
        g.invite(closed, friend["username"], user=bo)
    pass_time(125)
came = {user["username"] for user in g.get_group(closed, user=bo)["people"]}
check(came == friends | {"bobo"}, "de man bjuder in kommer med")
check(len([n for n in m.notifications(user=bo) if n["kind"] == "group_joined"]) == 3, "och man får veta det")
asked = g.create_group(g.Group(name="Bos kö", kind="ask"), user=bo)["id"]
pass_time(420)
queue = g.get_group(asked, user=bo)
check(queue["members"] == 1 and 3 <= len(queue["requests"]) <= 7, f"till gruppen där man måste fråga står de i kö ({len(queue['requests'])})")
opened = g.edit_group(asked, g.Group(name="Bos kö", kind="open"), user=bo)
check(opened["members"] == 1 + len(queue["requests"]) and not opened["requests"], "öppnas gruppen kommer alla i kön med")
check(refused(g.create_group, g.Group(name="Konstig", kind="hemlig"), user=bo) == 400, "okänd sort nekas")
bot_clock.LIVE_SCALE = 0.00001
for _ in range(250):
    bot_clock.bot_tick(bo)
where = query("SELECT group_id, COUNT(*) FROM posts WHERE group_id IS NOT NULL AND user_id != 1 AND id > ? GROUP BY group_id", hidden)
inside = sum(n for group, n in where if group in (club, bikes, secret, mine, closed, asked))
check(inside > 30 and len(where) > 8 and dict(where).get(mine), f"de skriver mest där du är med ({inside} av {sum(n for _, n in where)})")
bad = query("SELECT COUNT(*) FROM posts WHERE group_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM group_members gm "
            "WHERE gm.group_id = posts.group_id AND gm.user_id = posts.user_id AND accepted)")[0][0]
check(bad == 0, "aldrig i en grupp de inte är med i")
memory_before = (dict(m.memory.groups), {k: v for k, v in m.memory.group_posts.items() if v}, dict(m.memory.posts))
m.memory.load()
check(memory_before[0][1] == m.memory.groups[1] and memory_before[1] == dict(m.memory.group_posts)
      and {k: v for k, v in memory_before[2].items() if v} == dict(m.memory.posts), "minnet stämmer med databasen")


# ---------- I webbläsaren ----------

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


def sign_in(browser, username, errors):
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


with vimmel(seed=people) as (db_file, uploads), sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    errors = []
    anna, bo, cia = (sign_in(browser, name, errors) for name in ("anna", "bo", "cia"))
    publish = lambda page, text: (page.fill("#post-form textarea", text), page.click("#post-form .button:text('Publicera')"))

    anna.click("#home .feed-tabs >> text=Grupper")
    expect(anna.locator("#no-groups")).to_have_text("Inga grupper än. Starta den första!")
    anna.click("#new-group")
    form = anna.locator("#group-form")
    form.locator("[name=name]").fill("Bok <b>klubben</b>")
    form.locator("[name=description]").fill("Vi läser.")
    form.locator("[name=icon]").select_option("📚")
    form.locator("[name=kind]").select_option("private")
    anna.screenshot(path=SHOTS / "60-ny-grupp.png")
    anna.click("#group-save")
    expect(anna.locator("#group-name")).to_have_text("Bok <b>klubben</b>")
    expect(anna.locator("#group-facts")).to_have_text("🔒 Privat · 1 medlem")
    invites = anna.locator("#invite-dialog")
    expect(invites.locator(".member-row")).to_have_count(1)  # bara Bo är hennes vän
    expect(invites).to_contain_text("Bjud in till Bok <b>klubben</b>")
    invites.get_by_role("button", name="Klar").click()
    publish(anna, "Hemligt boktips")
    expect(anna.locator("#group-posts .post-text")).to_have_text(["Hemligt boktips"])
    group_id = re.search(r"\d+$", anna.url)[0]
    post_id = anna.locator("#group-posts .post").get_attribute("data-id")
    check(True, "starta en privat grupp och skriva i den")

    # Det Bo inte får se
    api = lambda page, method, path, **data: page.request.fetch(URL + "/api/" + path, method=method, **data)
    vote = {"data": {"option": None}}
    codes = [api(bo, *call[:2], **(call[2] if len(call) > 2 else {})).status for call in [
        ("GET", f"posts?group={group_id}"), ("GET", f"updates?group={group_id}"), ("GET", f"posts/{post_id}"),
        ("GET", f"posts/{post_id}/comments"), ("POST", f"posts/{post_id}/comments", {"form": {"text": "x"}}),
        ("POST", f"posts/{post_id}/reaction", {"data": {"emoji": "🔥"}}), ("PUT", f"posts/{post_id}/vote", vote),
        ("POST", f"posts/{post_id}/additions", {"form": {"text": "x"}}),
        ("POST", "posts", {"form": {"text": "x", "group": group_id}}), ("DELETE", f"posts/{post_id}"),
        ("PUT", f"groups/{group_id}", {"data": {"name": "Min"}}), ("DELETE", f"groups/{group_id}"),
        ("POST", f"groups/{group_id}/members/bo"), ("DELETE", f"groups/{group_id}/members/anna"),
        ("GET", f"groups/{group_id}"), ("POST", f"groups/{group_id}/join"), ("DELETE", f"groups/{group_id}/join"),
        ("GET", f"groups/{group_id}/friends"), ("POST", f"groups/{group_id}/invites/bo")]]
    check(codes[9] == 403 and codes[:9] + codes[10:] == [404] * 18, f"utanför finns gruppen inte {codes}")
    seen = [api(bo, "GET", path).text() for path in ("posts?feed=friends", "posts?feed=all", "posts?author=anna",
                                                     f"live?posts={post_id}&comments={post_id}", "users/anna", "groups")]
    check(not any("Hemligt" in text or "klubben" in text for text in seen),
          "den syns inte heller i listan, flöden, på profilen eller i uppdateringen")

    check(api(anna, "POST", f"groups/{group_id}/invites/cia").status == 403, "den som inte är ens vän går inte att bjuda in")
    anna.get_by_role("button", name="Bjud in vänner").click()
    toggle = invites.locator(".member-row", has_text="Bo Berg").locator("button")
    toggle.click()
    expect(toggle).to_have_text("✓ Inbjuden")
    toggle.click()
    expect(toggle).to_have_text("Bjud in")
    check(api(bo, "GET", f"groups/{group_id}").status == 404, "inbjudan går att ångra")
    toggle.click()
    expect(toggle).to_have_text("✓ Inbjuden")
    anna.screenshot(path=SHOTS / "61-bjud-in.png")
    invites.get_by_role("button", name="Klar").click()
    expect(bo.locator("#toast")).to_contain_text("Anna Ek bjöd in dig till Bok <b>klubben</b>", timeout=12000)
    bo.goto(URL + "/#/grupper")
    expect(bo.locator(".group-section h3")).to_have_text(["💌 Du är inbjuden"])
    expect(bo.locator(".group-row")).to_contain_text("Anna Ek har bjudit in dig")
    bo.screenshot(path=SHOTS / "66-inbjuden.png")
    bo.locator(".group-row").get_by_role("button", name="Nej tack").click()
    expect(bo.locator("#no-groups")).to_be_visible()
    check(api(bo, "GET", f"groups/{group_id}").status == 404, "tackar man nej försvinner gruppen")
    api(anna, "POST", f"groups/{group_id}/invites/bo")
    bo.goto(URL + f"/#/g/{group_id}")
    expect(bo.locator("#group-locked")).to_be_visible()
    expect(bo.locator("#group-invited")).to_have_text("💌 Anna Ek har bjudit in dig")
    expect(bo.locator("#post-form")).to_be_hidden()
    bo.locator("#group-buttons").get_by_role("button", name="Gå med").click()
    expect(bo.locator("#group-posts .post-text")).to_have_text(["Hemligt boktips"])
    expect(anna.locator("#toast")).to_contain_text("Bo Berg gick med i Bok <b>klubben</b>", timeout=12000)
    expect(anna.locator("#group-facts")).to_contain_text("2 medlemmar", timeout=12000)
    check(True, "man blir inbjuden, tackar ja och ser då inläggen")

    publish(bo, "Tack för att jag fick komma in")
    expect(anna.locator("#group-posts .post-text").first).to_have_text("Tack för att jag fick komma in", timeout=12000)
    bo.click("#home-link")
    expect(bo.locator("#posts .post-group").first).to_have_text("📚 Bok <b>klubben</b> 🔒")
    expect(bo.locator("#post-form")).to_be_visible()
    publish(bo, "Vanligt inlägg")
    expect(bo.locator("#posts .post").first.locator(".post-group")).to_have_count(0)
    bo.screenshot(path=SHOTS / "62-grupp-i-flodet.png")
    bo.goto(URL + "/#/upptack")
    expect(bo.locator("#posts .post-text")).to_have_text(["Vanligt inlägg"])
    check(True, "i Vänner står vilken grupp det kommer från, och i Upptäck syns det inte")

    # Den som startat gruppen bestämmer
    card = anna.locator("#group-posts .post").first
    expect(card.locator(".edit")).to_have_count(0)
    card.locator(".delete").click()
    expect(anna.locator("#group-posts .post-text")).to_have_text(["Hemligt boktips"])
    api(bo, "POST", f"posts/{post_id}/comments", form={"text": "Bra tips"})
    anna.locator("#group-members summary").click()
    anna.locator("#group-people .member-row", has_text="Bo Berg").get_by_role("button", name="Ta bort").click()
    expect(anna.locator("#group-facts")).to_contain_text("1 medlem")
    check(api(bo, "GET", f"posts/{post_id}").status == 404 and "Hemligt" not in api(bo, "GET", "posts?feed=friends").text(),
          "den som startat gruppen tar bort inlägg och medlemmar, och då är det stängt igen")

    # Öppen grupp, en där man måste fråga, ändra och ta bort
    bo.goto(URL + "/#/grupper")
    bo.click("#new-group")
    bo.locator("#group-form [name=name]").fill("bok <b>KLUBBEN</b>")
    bo.click("#group-save")
    expect(bo.locator("#group-form .error")).to_have_text("Det finns redan en grupp som heter så")
    bo.locator("#group-form [name=name]").fill("Glasspartiet")
    bo.click("#group-save")
    expect(bo.locator("#group-facts")).to_have_text("Öppen · 1 medlem")
    publish(bo, "Glass åt alla")
    cia.goto(URL + "/#/grupper")
    expect(cia.locator(".group-section h3")).to_have_text(["Hitta grupper"])
    cia.fill("#group-search", "glass")
    expect(cia.locator(".group-row")).to_have_count(1)
    cia.locator(".group-row").get_by_role("button", name="Gå med").click()
    expect(cia.locator("#group-posts .post-text")).to_have_text(["Glass åt alla"])
    cia.get_by_role("button", name="Medlem. Lämna?").click()
    expect(cia.locator("#group-buttons")).to_have_text("Gå med")
    expect(cia.locator("#post-form")).to_be_hidden()
    expect(cia.locator("#group-posts .post-text")).to_have_text(["Glass åt alla"])
    check(api(cia, "POST", "posts", form={"text": "x", "group": re.search(r"\d+$", bo.url)[0]}).status == 403,
          "öppna grupper kan alla läsa och gå med i, men bara medlemmar skriver")
    bo.get_by_role("button", name="Ändra gruppen").click()
    bo.locator("#group-form [name=kind]").select_option("ask")
    bo.click("#group-save")
    expect(bo.locator("#group-facts")).to_have_text("Öppen, men man måste fråga · 1 medlem")
    cia.get_by_role("button", name="Be om att gå med").click(timeout=12000)
    expect(cia.locator("#group-buttons")).to_have_text("Förfrågan skickad")
    expect(cia.locator("#group-posts .post-text")).to_have_text(["Glass åt alla"])
    expect(bo.locator("#toast")).to_contain_text("Cia Dal vill gå med i Glasspartiet", timeout=12000)
    expect(bo.locator("#group-requests")).to_contain_text("Cia Dal", timeout=12000)
    bo.get_by_role("button", name="Släpp in").click()
    expect(bo.locator("#group-facts")).to_contain_text("2 medlemmar")
    expect(cia.locator("#toast")).to_contain_text("Bo Berg släppte in dig i Glasspartiet", timeout=12000)
    expect(cia.locator("#post-form")).to_be_visible(timeout=12000)
    check(True, "måste man fråga kan man läsa ändå, och skriva när man blivit insläppt")
    bo.get_by_role("button", name="Ändra gruppen").click()
    expect(bo.locator("#group-form [name=kind]")).to_have_value("ask")
    bo.locator("#group-form [name=kind]").select_option("private")
    bo.click("#group-save")
    expect(cia.locator("#group-facts")).to_contain_text("🔒 Privat", timeout=12000)
    cia.get_by_role("button", name="Medlem. Lämna?").click()
    expect(cia.locator("#no-groups")).to_be_visible()
    check("Glasspartiet" not in api(cia, "GET", "groups").text(), "lämnar man en privat grupp finns den inte längre för en")
    cia.goto(bo.url)
    expect(cia.locator("#group-error")).to_have_text("Gruppen finns inte")
    check(api(bo, "DELETE", f"groups/{re.search(r'[0-9]+$', bo.url)[0]}/join").status == 400, "den som startat kan inte bara lämna")
    bo.get_by_role("button", name="Ta bort gruppen").click()
    expect(bo.locator("#group-list")).not_to_contain_text("Glasspartiet")
    cia.reload()
    expect(cia.locator("#group-error")).to_have_text("Gruppen finns inte")
    check(True, "en borttagen grupp är borta")
    check(not errors, f"inga JavaScript-fel {errors}")
    browser.close()

with vimmel(bots=True) as (db_file, uploads), sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_context(viewport={"width": 1280, "height": 1500}, color_scheme="dark").new_page()
    page.goto(URL)
    page.click("#tab-register")
    form = page.locator("#register-form")
    for field, value in [("name", "Eva Ny"), ("username", "eva"), ("password", "hemligt123")]:
        form.locator(f"[name={field}]").fill(value)
    form.locator("button").click()
    expect(page.locator("#app")).to_be_visible()
    page.goto(URL + "/#/grupper")
    expect(page.locator(".group-row")).to_have_count(len(bg.GROUPS) - 2)
    expect(page.locator(".group-section h3")).to_have_text(["Hitta grupper"])
    page.screenshot(path=SHOTS / "63-grupper-dark.png")
    page.fill("#group-search", "månen")
    page.locator(".group-row strong", has_text="Avskaffa månen NU").click()
    expect(page.locator("#group-posts .post")).to_have_count(3)
    page.screenshot(path=SHOTS / "67-manen-dark.png")
    page.goto(URL + "/#/grupper")
    page.fill("#group-search", "")
    page.locator(".group-row", has_text="Valstugan").get_by_role("button", name="Gå med").click()
    expect(page.locator("#group-posts .post")).to_have_count(3)
    page.screenshot(path=SHOTS / "64-valstugan-dark.png")
    check(True, "de färdiga grupperna finns i listan och går att gå med i")
    browser.close()
    print("ALLT GICK BRA")
