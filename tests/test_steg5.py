"""Klickar igenom steg 5: ändra, ta bort och bygg vidare."""
import os
import subprocess

from playwright.sync_api import expect, sync_playwright

from common import PROJECT, old_version, SHOTS, URL, check, status, vimmel
from bilder import file, png


def databas_fran_steg4(db_file, uploads):
    code = ("import old_main as m; m.init_db()\n"
            "with m.db() as c:\n"
            "    c.execute('INSERT INTO users (username,name,password_hash) VALUES (?,?,?)',"
            " ('gammal','Gammal Vän', m.hasher.hash('hemligt123')))\n"
            "    c.execute('INSERT INTO posts (user_id,text) VALUES (1,?)', ('Inlägg från förr',))\n"
            "    c.execute('INSERT INTO comments (post_id,user_id,text) VALUES (1,1,?)', ('Gammal kommentar',))\n")
    subprocess.run([str(PROJECT / "venv/Scripts/python.exe"), "-c", code], check=True,
                   cwd=old_version("6ff9048"),
                   env={**os.environ, "VIMMEL_DB": str(db_file), "VIMMEL_UPLOADS": str(uploads)})


with vimmel(seed=databas_fran_steg4) as (db_file, uploads), sync_playwright() as p:
    for method in ("PUT", "DELETE"):
        import urllib.request, urllib.error
        for path in ("/api/posts/1", "/api/comments/1", "/api/additions/1"):
            try:
                urllib.request.urlopen(urllib.request.Request(URL + path, method=method))
                code = 200
            except urllib.error.HTTPError as e:
                code = e.code
            assert code == 401, (method, path, code)
    check(True, "ändra och ta bort kräver inloggning")

    browser = p.chromium.launch(channel="msedge", headless=True)
    errors, confirm = [], {"accept": True, "asked": []}

    def new_page():
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))

        def on_dialog(d):
            if d.type != "confirm":
                errors.append("dialog: " + d.message)
            confirm["asked"].append(d.message)
            d.accept() if confirm["accept"] else d.dismiss()

        page.on("dialog", on_dialog)
        page.goto(URL)
        return page

    def register(page, name, username):
        page.click("#tab-register")
        form = page.locator("#register-form")
        form.locator("[name=name]").fill(name)
        form.locator("[name=username]").fill(username)
        form.locator("[name=password]").fill("hemligt123")
        form.locator("button").click()
        expect(page.locator("#app")).to_be_visible()

    def api(page, path, method="get", **kw):
        return getattr(page.request, method)(URL + "/api/" + path, **kw)

    def count_files():
        return len(list(uploads.iterdir()))

    old = new_page()
    old.fill("#login-form [name=username]", "gammal")
    old.fill("#login-form [name=password]", "hemligt123")
    old.click("#login-form button")
    expect(old.locator("#posts .post-text")).to_have_text("Inlägg från förr")
    old.click(".comment-toggle")
    expect(old.locator(".comment-text")).to_have_text("Gammal kommentar")
    check(True, "databasen från steg 4 uppgraderas")

    me, lisa = new_page(), new_page()
    register(me, "Testa Testsson", "testare")
    register(lisa, "Lisa Lund", "lisa")
    me.reload()
    me.click("#tab-explore")
    lisa.click("#tab-explore")

    # Skapa med och utan bygg vidare
    composer = me.locator("#post-form")
    composer.locator("textarea").fill("Stängt inlägg")
    composer.get_by_role("button", name="Publicera").click()
    expect(me.locator("#posts .post")).to_have_count(2)
    composer.locator("textarea").fill("Vi skriver en saga ihop")
    composer.locator("select").select_option("all")
    composer.locator("input[type=file]").set_input_files(file("o.png", png(600, 300)))
    composer.get_by_role("button", name="Publicera").click()
    expect(me.locator("#posts .post")).to_have_count(3)
    expect(composer.locator("select")).to_have_value("none")
    open_post, closed_post = me.locator("#posts .post").nth(0), me.locator("#posts .post").nth(1)
    expect(open_post.locator(".extend-row select")).to_have_value("all")
    expect(closed_post.locator(".extend-row select")).to_have_value("none")
    ids = [x["id"] for x in api(me, "posts").json()]
    open_id, closed_id, old_id = ids

    lisa.reload()
    l_open, l_closed = lisa.locator("#posts .post").nth(0), lisa.locator("#posts .post").nth(1)
    expect(l_open.locator(".add-on")).to_have_count(1)
    expect(l_closed.locator(".add-on")).to_have_count(0)
    expect(lisa.locator("#posts .edit, #posts .delete")).to_have_count(0)
    check(True, "bara ägaren ser ändra/ta bort, andra kan bara bygga på öppna inlägg")
    check(api(lisa, f"posts/{closed_id}/additions", "post", multipart={"text": "x"}).status == 403,
          "stängt inlägg går inte att bygga på")

    l_open.locator(".add-on").click()
    addition_form = l_open.locator(".addition-form")
    expect(addition_form.locator("textarea")).to_be_focused()
    addition_form.get_by_role("button", name="Lägg till").click()
    expect(addition_form.locator(".error")).to_have_text("Skriv något eller välj en bild")
    addition_form.locator("textarea").fill("...och sen kom en drake 🐉\nDen var lila.")
    addition_form.locator("input[type=file]").set_input_files(file("d.png", png(300, 200)))
    addition_form.get_by_role("button", name="Lägg till").click()
    expect(l_open.locator(".addition")).to_have_count(1)
    expect(addition_form).to_be_hidden()
    expect(l_open.locator(".addition-image")).to_have_js_property("naturalWidth", 300)

    me.reload()
    addition = open_post.locator(".addition")
    expect(addition.locator(".person")).to_contain_text("Lisa Lund")
    expect(addition.locator(".post-text")).to_have_text("...och sen kom en drake 🐉\nDen var lila.", use_inner_text=True)
    expect(addition.get_by_role("button", name="Ändra")).to_have_count(0)
    expect(addition.get_by_role("button", name="Ta bort")).to_have_count(1)
    open_post.locator(".add-on").click()
    open_post.locator(".addition-form textarea").fill("Draken ville ha fika.")
    open_post.locator(".addition-form").get_by_role("button", name="Lägg till").click()
    expect(addition).to_have_count(2)
    closed_post.locator(".add-on").click()
    closed_post.locator(".addition-form textarea").fill("Mitt eget tillägg")
    closed_post.locator(".addition-form").get_by_role("button", name="Lägg till").click()
    expect(closed_post.locator(".addition")).to_have_count(1)
    check(True, "tillägg syns i inlägget, ägaren kan alltid lägga till")
    me.screenshot(path=SHOTS / "15-bygg-vidare.png", full_page=True)

    # Ändra tillägg
    lisa.reload()
    mine = l_open.locator(".addition", has_text="Lisa Lund")
    expect(l_open.locator(".addition", has_text="Testa Testsson").get_by_role("button")).to_have_count(0)
    mine.get_by_role("button", name="Ändra").click()
    editor = lisa.locator("#edit-form")
    expect(editor.locator("textarea")).to_have_value("...och sen kom en drake 🐉\nDen var lila.")
    expect(editor.locator(".preview")).to_be_visible()
    editor.locator("textarea").fill("Draken var grön.")
    editor.get_by_role("button", name="Spara").click()
    expect(lisa.locator("#edit-dialog")).to_be_hidden()
    expect(mine.locator(".post-text")).to_have_text("Draken var grön.")
    expect(mine.locator(".muted")).to_contain_text("ändrat")
    expect(mine.locator(".addition-image")).to_have_js_property("naturalWidth", 300)
    check(True, "ändra text behåller bilden")

    addition_ids = [a["id"] for a in api(me, "posts").json()[0]["additions"]]
    check(api(lisa, f"additions/{addition_ids[1]}", "put", multipart={"text": "hack"}).status == 403
          and api(lisa, f"additions/{addition_ids[1]}", "delete").status == 403
          and api(lisa, f"posts/{open_id}", "put", multipart={"text": "hack"}).status == 403
          and api(lisa, f"posts/{open_id}", "delete").status == 403,
          "man kan inte ändra eller ta bort andras")

    # Ändra inlägg
    me.reload()
    open_post.locator(".edit").click()
    editor = me.locator("#edit-form")
    expect(me.locator("#edit-title")).to_have_text("Ändra inlägget")
    expect(editor.locator("textarea")).to_have_value("Vi skriver en saga ihop")
    expect(editor.locator(".preview")).to_be_visible()
    me.screenshot(path=SHOTS / "16-andra.png")

    # för stor fil: den gamla bilden ska finnas kvar
    editor.locator("input[type=file]").set_input_files(
        file("stor.png", b"\x89PNG\r\n\x1a\n" + bytes(11 * 1024 * 1024)))
    expect(editor.locator(".error")).to_have_text("Bilden får vara högst 10 MB")
    expect(editor.locator(".preview img")).to_have_js_property("naturalWidth", 600)
    editor.get_by_role("button", name="Avbryt").click()

    open_post.locator(".edit").click()
    editor.locator("textarea").fill("Får inte sparas")
    editor.get_by_role("button", name="Avbryt").click()
    expect(open_post.locator(".original .post-text")).to_have_text("Vi skriver en saga ihop")

    before = count_files()
    open_post.locator(".edit").click()
    editor.locator("input[type=file]").set_input_files(file("ny.png", png(500, 200)))
    editor.get_by_role("button", name="Spara").click()
    expect(open_post.locator(".post-image")).to_have_js_property("naturalWidth", 500)
    check(count_files() == before, "byta bild raderar den gamla")
    open_post.locator(".extend-row select").select_option("none")
    expect(open_post.locator(".saved")).to_have_text("Sparat ✓")
    me.reload()
    expect(open_post.locator(".original .muted")).to_contain_text("ändrat")
    expect(open_post.locator(".original .muted")).not_to_contain_text("öppet")
    expect(open_post.locator(".addition")).to_have_count(2)
    check(api(lisa, f"posts/{open_id}/additions", "post", multipart={"text": "x"}).status == 403,
          "stänger man inlägget kan andra inte längre bygga på")

    open_post.locator(".edit").click()
    editor.locator(".remove-image").click()
    editor.get_by_role("button", name="Spara").click()
    expect(open_post.locator(".post-image")).to_have_count(0)
    check(count_files() == before - 1, "ta bort bilden ur inlägget")
    open_post.locator(".edit").click()
    expect(editor.locator(".preview")).to_be_hidden()
    editor.locator("textarea").fill("")
    editor.get_by_role("button", name="Spara").click()
    expect(editor.locator(".error")).to_have_text("Skriv något eller välj en bild")
    editor.get_by_role("button", name="Avbryt").click()
    check(api(me, f"posts/{open_id}/extend", "put", data={"extend": "x"}).status == 400,
          "okänt val nekas")

    closed_post.locator(".edit").click()
    editor.get_by_role("button", name="Spara").click()
    expect(me.locator("#edit-dialog")).to_be_hidden()
    expect(closed_post.locator(".original .muted")).not_to_contain_text("ändrat")
    check(True, "spara utan ändring märker inte som ändrat")

    # Ta bort tillägg
    confirm["accept"] = False
    lisas_addition = open_post.locator(".addition", has_text="Lisa Lund")
    lisas_addition.get_by_role("button", name="Ta bort").click()
    expect(addition).to_have_count(2)
    confirm["accept"] = True
    before = count_files()
    lisas_addition.get_by_role("button", name="Ta bort").click()
    expect(addition).to_have_count(1)
    check(count_files() == before - 1, "ägaren tar bort andras tillägg och bilden, efter fråga")

    # Kommentarer
    api(me, f"posts/{open_id}/comments", "post", multipart={"text": "Min kommentar"})
    lisas = api(lisa, f"posts/{open_id}/comments", "post",
                multipart={"text": "Lisas kommentar", "image": file("k.png", png(50, 50))}).json()
    api(me, f"posts/{open_id}/comments", "post",
        multipart={"text": "Mitt svar", "parent_id": str(lisas["id"]), "image": file("s.png", png(60, 60))})
    me.reload()
    open_post.locator(".comment-toggle").click()
    threads, toggle = open_post.locator(".thread"), open_post.locator(".comment-toggle")
    first, second = threads.nth(0).locator(":scope > .comment"), threads.nth(1).locator(":scope > .comment")
    expect(second.get_by_role("button", name="Ändra")).to_have_count(0)
    expect(second.get_by_role("button", name="Ta bort")).to_have_count(0)
    first.get_by_role("button", name="Ändra").click()
    expect(me.locator("#edit-title")).to_have_text("Ändra kommentaren")
    expect(editor.locator("textarea")).to_have_js_property("maxLength", 1000)
    editor.locator("textarea").fill("Ändrad kommentar")
    editor.get_by_role("button", name="Spara").click()
    expect(first.locator(".comment-text")).to_have_text("Ändrad kommentar")
    expect(first).to_contain_text("ändrad")
    first.get_by_role("button", name="Ändra").click()  # går att ändra igen
    expect(editor.locator("textarea")).to_have_value("Ändrad kommentar")
    editor.get_by_role("button", name="Avbryt").click()
    first.get_by_role("button", name="Svara").click()
    expect(threads.nth(0).locator(".comment-form [name=text]")).to_have_value("")
    check(True, "ändra egen kommentar")

    reply = threads.nth(1).locator(".replies .comment")
    reply.get_by_role("button", name="Ta bort").click()
    expect(reply).to_have_count(0)
    expect(toggle).to_have_text("💬 2 kommentarer")
    first.get_by_role("button", name="Ta bort").click()
    expect(threads).to_have_count(1)
    expect(toggle).to_have_text("💬 1 kommentar")

    api(me, f"posts/{open_id}/comments", "post",
        multipart={"text": "Svar ett", "parent_id": str(lisas["id"]), "image": file("t.png", png(70, 70))})
    before = count_files()
    check(api(lisa, f"comments/{lisas['id']}", "delete").status == 200, "Lisa tar bort sin tråd")
    check(count_files() == before - 2, "kommentarens och svarens bilder raderas")
    check(api(me, f"posts/{open_id}/comments").json() == [], "svaren försvinner med kommentaren")

    # Ta bort inlägg med allt innehåll
    api(lisa, f"posts/{closed_id}/comments", "post", multipart={"text": "hej", "image": file("c.png", png(20, 20))})
    api(me, f"posts/{closed_id}/additions", "post", multipart={"text": "t", "image": file("c.png", png(30, 30))})
    api(lisa, f"posts/{closed_id}/reaction", "post", data={"emoji": "❤️"})
    me.reload()
    before = count_files()
    confirm["accept"] = False
    closed_post.locator(".delete").click()
    expect(me.locator("#posts .post")).to_have_count(3)
    confirm["accept"] = True
    closed_post.locator(".delete").click()
    expect(me.locator("#posts .post")).to_have_count(2)
    check(count_files() == before - 2, "inläggets alla bilder raderas")
    check(closed_id not in [x["id"] for x in api(me, "posts").json()]
          and api(me, f"posts/{closed_id}/comments").status == 404, "inlägget och kommentarerna är borta")

    # Profilsidan
    me.click("#me-link")
    expect(me.locator("#profile-posts .post")).to_have_count(1)
    me.locator("#profile-posts .edit").click()
    editor.locator("textarea").fill("Ändrat från profilen")
    editor.get_by_role("button", name="Spara").click()
    expect(me.locator("#profile-posts .original .post-text")).to_have_text("Ändrat från profilen")
    me.locator("#profile-posts .delete").click()
    expect(me.locator("#no-profile-posts")).to_be_visible()
    me.click("#home-link")
    me.click("#tab-explore")
    expect(me.locator("#posts .post")).to_have_count(1)
    check(True, "ändra och ta bort funkar på profilen")

    check(not errors, f"inga JavaScript-fel {errors}")
    browser.close()
    print("ALLT GICK BRA")
