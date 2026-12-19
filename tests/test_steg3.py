"""Klickar igenom steg 3: nytt upplägg, händelser, profil och sök."""
import os
import sqlite3
import subprocess
import sys

from playwright.sync_api import expect, sync_playwright

from common import PROJECT, old_version, SHOTS, URL, check, vimmel
from bilder import file, png


def gammal_databas(db_file, uploads):
    """Skapar en databas med förra stegets kod, för att testa uppgraderingen."""
    code = ("import old_main as m; m.init_db()\n"
            "with m.db() as c:\n"
            "    c.execute('INSERT INTO users (username,name,password_hash) VALUES (?,?,?)',"
            " ('gammal','Gammal Vän', m.hasher.hash('hemligt123')))\n"
            "    c.execute('INSERT INTO posts (user_id,text) VALUES (1,?)', ('Inlägg från förr',))\n")
    subprocess.run([sys.executable, "-c", code], check=True,
                   cwd=old_version("3830b03"),
                   env={**os.environ, "VIMMEL_DB": str(db_file), "VIMMEL_UPLOADS": str(uploads)})


def sql(db_file, statement, *values):
    conn = sqlite3.connect(db_file)
    with conn:
        rows = conn.execute(statement, values).fetchall()
    conn.close()
    return rows


with vimmel(seed=gammal_databas) as (db_file, uploads), sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    errors, confirm = [], {"accept": False}

    def new_page():
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))

        def on_dialog(d):
            if d.type != "confirm":
                errors.append("dialog: " + d.message)
            d.accept() if confirm["accept"] else d.dismiss()

        page.on("dialog", on_dialog)
        page.goto(URL)
        return page

    def api(page, path, **kw):
        method = kw.pop("method", "post" if kw else "get")
        return getattr(page.request, method)(URL + "/api/" + path, **kw)

    # Uppgradering av gammal databas
    old = new_page()
    old.fill("#login-form [name=username]", "gammal")
    old.fill("#login-form [name=password]", "hemligt123")
    old.click("#login-form button")
    expect(old.locator("#me-name")).to_have_text("Gammal Vän")
    expect(old.locator("#posts .post-text")).to_have_text("Inlägg från förr")
    old.click("#me-link")
    expect(old.locator("#profile-name")).to_have_text("Gammal Vän")
    check(True, "gammalt konto och inlägg finns kvar efter uppgraderingen")

    def register(page, name, username):
        page.click("#tab-register")
        form = page.locator("#register-form")
        form.locator("[name=name]").fill(name)
        form.locator("[name=username]").fill(username)
        form.locator("[name=password]").fill("hemligt123")
        form.locator("button").click()
        expect(page.locator("#app")).to_be_visible()

    lisa = new_page()
    register(lisa, "Lisa Lund", "lisa")
    api(lisa, "posts", multipart={"text": "Lisas inlägg"})
    asa = new_page()
    register(asa, "Åsa Öberg", "asa")

    page = new_page()
    register(page, "Testa Testsson", "testare")
    api(page, "posts", multipart={"text": "Mitt eget inlägg"})
    page.reload()

    # Upplägget
    me, logo, out = (page.locator(s).bounding_box() for s in ("#me-link", "#home-link", "#logout"))
    check(me["x"] < 40 and me["y"] < 30, "egen profil uppe till vänster")
    check(abs(logo["x"] + logo["width"] / 2 - 640) < 10 and out["x"] > 1100, "Vimmel i mitten, logga ut till höger")
    check(page.locator(".menu").count() == 0, "gamla menyn är borta")

    # Flikarna på vänsterkanten
    tabs = page.locator(".dock-tabs")
    expect(tabs).to_have_css("width", "0px")
    handle = page.locator(".dock-handle").bounding_box()
    check(handle["x"] == 0 and 300 < handle["y"] + handle["height"] / 2 < 500, "flikrutan sitter mitt på vänsterkanten")
    page.hover(".dock-handle")
    expect(tabs).to_have_css("width", "200px")
    page.screenshot(path=SHOTS / "7-flikar.png")
    page.mouse.move(700, 100)
    expect(tabs).to_have_css("width", "0px")
    check(True, "flikarna fälls ut när musen är där och in när den lämnar")

    drawer = page.locator("#drawer")

    def tab(name):
        page.hover(".dock-handle")
        page.click(f"#dock [data-panel={name}]")

    page.hover(".dock-handle")
    page.click("#chat-tab")
    expect(page.locator("#no-chats")).to_have_text("Inga meddelanden än.")
    expect(page.locator(".layout")).to_be_hidden()
    page.go_back()
    expect(page.locator(".layout")).to_be_visible()
    tab("notifications")
    expect(page.locator("#no-requests")).to_be_visible()
    tab("notifications")
    expect(drawer).to_be_hidden()
    tab("notifications")
    page.click("#drawer-close")
    expect(drawer).to_be_hidden()
    tab("notifications")
    page.keyboard.press("Escape")
    expect(drawer).to_be_hidden()
    page.mouse.move(700, 100)
    expect(tabs).to_have_css("width", "0px")
    tab("notifications")
    page.mouse.click(1000, 600)
    expect(drawer).to_be_hidden()
    check(True, "meddelanden är en egen sida, och aviseringar öppnas och går att stänga")

    # Sök
    tab("search")
    box, results = page.locator("#search-input"), page.locator("#search-results .person")
    expect(box).to_be_focused()
    for query, expected in [("lis", "Lisa Lund"), ("ÅSA", "Åsa Öberg"), ("öb", "Åsa Öberg"), ("@lisa", "Lisa Lund")]:
        box.fill(query)
        expect(results).to_have_count(1)
        expect(results).to_contain_text(expected)
    box.fill("zzz")
    expect(page.locator("#search-message")).to_have_text("Ingen hittades.")
    expect(results).to_have_count(0)
    box.fill("%")
    expect(page.locator("#search-message")).to_be_visible()
    box.fill("")
    expect(page.locator("#search-message")).to_be_hidden()
    box.fill("lisa")
    expect(results).to_have_count(1)
    page.screenshot(path=SHOTS / "8-sok.png")
    results.click()
    expect(page.locator("#profile-name")).to_have_text("Lisa Lund")
    expect(drawer).to_be_hidden()
    expect(page.locator("#edit-profile")).to_be_hidden()
    expect(page.locator("#profile-posts .post")).to_have_count(1)
    expect(page.locator("#profile-posts .post-text")).to_have_text("Lisas inlägg")
    expect(page.locator("#home")).to_be_hidden()
    page.reload()
    expect(page.locator("#profile-name")).to_have_text("Lisa Lund")
    check(True, "sök hittar personer (även å/ö) och går till deras profil")

    page.click("#home-link")
    page.click("#tab-explore")
    expect(page.locator("#posts .post")).to_have_count(3)
    page.locator("#posts .person", has_text="Lisa Lund").click()
    expect(page.locator("#profile-name")).to_have_text("Lisa Lund")
    page.go_back()
    expect(page.locator("#home")).to_be_visible()
    check(True, "namn i flödet leder till profilen, och bakåtknappen funkar")

    # Min profil
    page.click("#me-link")
    expect(page.locator("#profile-name")).to_have_text("Testa Testsson")
    expect(page.locator("#profile-posts .post")).to_have_count(1)
    form = page.locator("#profile-form")
    page.click("#edit-profile")
    expect(form.locator("[name=name]")).to_have_value("Testa Testsson")
    form.locator("[name=name]").fill("Testa T")
    form.locator("[name=mood]").fill("☕ behöver kaffe")
    form.locator("[name=bio]").fill("Gillar fika.\nOch spel.")
    form.get_by_label("Fika").check()
    form.get_by_label("Gaming").check()
    form.locator("[name=avatar]").set_input_files(file("jag.png", png(200, 200)))
    form.locator("[name=cover]").set_input_files(file("omslag.png", png(900, 300)))
    page.screenshot(path=SHOTS / "9-redigera.png")
    form.get_by_role("button", name="Spara").click()
    expect(page.locator("#profile-dialog")).to_be_hidden()
    expect(page.locator("#profile-name")).to_have_text("Testa T")
    expect(page.locator("#me-name")).to_have_text("Testa T")
    expect(page.locator("#me-avatar img")).to_have_js_property("naturalWidth", 200)
    expect(page.locator("#profile-avatar img")).to_have_js_property("naturalWidth", 200)
    expect(page.locator("#profile-posts .post img.avatar")).to_have_count(1)
    expect(page.locator("#profile-mood")).to_have_text("☕ behöver kaffe")
    check(page.locator("#profile-bio").inner_text() == "Gillar fika.\nOch spel.", "beskrivning med radbrytning")
    expect(page.locator("#profile-interests .chip")).to_have_text(["Fika", "Gaming"])
    check("omslag" not in page.locator("#profile-cover").get_attribute("style")
          and "/uploads/" in page.locator("#profile-cover").get_attribute("style"), "omslagsbilden visas")
    page.reload()
    expect(page.locator("#profile-interests .chip")).to_have_count(2)
    page.screenshot(path=SHOTS / "10-profil.png")
    check(True, "profilen sparas och syns överallt")

    files = set(uploads.iterdir())
    page.click("#edit-profile")
    expect(form.get_by_label("Fika")).to_be_checked()
    form.get_by_label("Fika").uncheck()
    form.locator("[name=avatar]").set_input_files(file("ny.png", png(100, 100)))
    form.get_by_role("button", name="Spara").click()
    expect(page.locator("#me-avatar img")).to_have_js_property("naturalWidth", 100)
    expect(page.locator("#profile-interests .chip")).to_have_text(["Gaming"])
    check(len(set(uploads.iterdir())) == len(files) and set(uploads.iterdir()) != files, "gamla profilbilden raderas")

    files = set(uploads.iterdir())
    page.click("#edit-profile")
    form.locator("[name=name]").fill("Får inte sparas")
    form.locator("[name=avatar]").set_input_files(file("ok.png", png(10, 10)))
    form.locator("[name=cover]").set_input_files(file("falsk.png", b"nej"))
    form.get_by_role("button", name="Spara").click()
    expect(form.locator(".error")).to_have_text("Bilden måste vara JPG, PNG, GIF eller WEBP")
    check(set(uploads.iterdir()) == files and api(page, "me").json()["name"] == "Testa T",
          "fel bild: inget sparas")
    form.get_by_role("button", name="Avbryt").click()
    check(api(page, "profile", multipart={"name": "   "}).status == 400, "tomt namn nekas")
    check(api(page, "profile", multipart={"name": "A", "mood": "x" * 61}).status == 400, "för långt humör nekas")
    r = api(page, "profile", multipart={"name": "Testa T", "interests": "Hackning"}).json()
    check(r["interests"] == [] and r["avatar"], "okända intressen ignoreras, bilder behålls utan ny fil")

    # Händelser
    page.click("#home-link")
    circles, story_form = page.locator("#stories .story"), page.locator("#story-form")
    expect(circles).to_have_count(1)
    expect(circles).to_have_class("story none")
    circles.click()
    expect(page.locator("#story-dialog")).to_be_visible()
    story_form.get_by_role("button", name="Lägg ut").click()
    expect(story_form.locator(".error")).to_have_text("Lägg till text, en emoji eller en bild")
    story_form.get_by_role("button", name="Avbryt").click()
    api(page, "stories", multipart={"text": "Fredag äntligen! 🎉"})
    api(page, "stories", multipart={"image": file("h.png", png(400, 700))})
    page.reload()
    expect(circles).to_have_class("story")

    viewer, bars = page.locator("#viewer"), page.locator("#viewer-progress span")
    text, image = page.locator("#viewer-text"), page.locator("#viewer-image")
    circles.first.click()
    expect(viewer).to_be_visible()
    expect(viewer.get_by_role("button", name="Stäng")).to_be_focused()
    expect(text).to_have_text("Fredag äntligen! 🎉")
    expect(image).to_be_hidden()
    expect(bars).to_have_count(2)
    page.screenshot(path=SHOTS / "11-handelse-text.png")
    expect(image).to_be_visible(timeout=7000)  # byter av sig själv efter 5 s
    expect(image).to_have_js_property("naturalWidth", 400)
    check(True, "händelser visas och byter av sig själva")
    page.screenshot(path=SHOTS / "12-handelse-bild.png")
    page.keyboard.press("ArrowLeft")
    expect(text).to_have_text("Fredag äntligen! 🎉")
    page.click("#viewer-prev")
    expect(text).to_have_text("Fredag äntligen! 🎉")
    page.click("#viewer-next")
    expect(image).to_be_visible()
    page.click("#viewer-next")
    expect(viewer).to_be_hidden()
    check(True, "bläddring fram och bak, stängs efter sista")

    check(api(lisa, "stories", multipart={"text": "<img src=x onerror=alert(1)>"}).status == 201, "Lisa lägger ut")
    api(asa, "stories", multipart={"text": "Åsas dag"})
    page.click("#tab-explore")
    expect(circles.locator(".story-name")).to_have_text(["Din händelse", "Åsa Öberg", "Lisa Lund"])
    page.screenshot(path=SHOTS / "13-startsida.png")
    circles.nth(2).click()
    expect(text).to_have_text("<img src=x onerror=alert(1)>")
    check(text.locator("img").count() == 0, "HTML i händelser visas som text")
    expect(page.locator("#viewer-delete")).to_be_hidden()
    page.click("#viewer-prev")
    expect(text).to_have_text("Åsas dag")
    page.click("#viewer-prev")
    expect(text).to_have_text("Åsas dag")  # egna är redan sedda och hoppas över
    page.locator("#viewer-who .person").click()
    expect(viewer).to_be_hidden()
    expect(page.locator("#profile-name")).to_have_text("Åsa Öberg")
    check(True, "andras händelser går att se och namnet leder till profilen")

    page.click("#home-link")
    page.click("#tab-explore")
    expect(circles).to_have_count(3)
    lisa_story = api(page, "stories").json()[2]["stories"][0]["id"]
    check(api(page, f"stories/{lisa_story}", method="delete").status == 404, "man kan inte ta bort andras")

    mine = api(page, "stories").json()[0]["stories"]
    files = set(uploads.iterdir())
    circles.first.click()
    page.click("#viewer-next")
    page.click("#viewer-delete")  # svarar Avbryt
    expect(viewer).to_be_visible()
    check(len(api(page, "stories").json()[0]["stories"]) == 2, "avbryt tar inte bort")
    confirm["accept"] = True
    page.click("#viewer-delete")
    expect(viewer).to_be_hidden()
    confirm["accept"] = False
    check([s["id"] for s in api(page, "stories").json()[0]["stories"]] == [mine[0]["id"]]
          and len(files - set(uploads.iterdir())) == 1, "egen händelse och dess bild tas bort")

    sql(db_file, "UPDATE stories SET created_at = datetime('now', '-25 hours') WHERE id = ?", mine[0]["id"])
    page.reload()
    expect(circles).to_have_count(3)
    expect(circles.first).to_have_class("story none")
    check(True, "händelser försvinner efter 24 timmar")
    check(api(page, "stories", multipart={"text": "x" * 201}).status == 400, "för lång händelse nekas")

    # Saknad profil, utloggning
    page.goto(URL + "/#/u/finnsinte")
    expect(page.locator("#profile-error")).to_have_text("Användaren finns inte")
    expect(page.locator("#profile")).to_be_hidden()
    tab("search")
    box.fill("lisa")
    expect(results).to_have_count(1)
    page.click("#logout")
    expect(page.locator("#auth")).to_be_visible()
    check("#" not in page.url, "adressen nollställs vid utloggning")
    register(page, "Ny Person", "nyperson")
    expect(page.locator("#home")).to_be_visible()
    expect(drawer).to_be_hidden()
    tab("search")
    expect(box).to_have_value("")
    expect(results).to_have_count(0)
    check(True, "inget från förra användaren ligger kvar")

    # Utgången session med en ruta öppen
    page.keyboard.press("Escape")
    page.click(".add-story")
    story_form.get_by_role("button", name="Aa Text").click()
    story_form.locator("textarea").fill("hej")
    page.context.clear_cookies()
    story_form.get_by_role("button", name="Lägg ut").click()
    expect(page.locator("#auth")).to_be_visible()
    expect(page.locator("dialog[open]")).to_have_count(0)
    check(True, "utgången session stänger rutor och visar inloggningen")

    page.set_viewport_size({"width": 700, "height": 700})
    register(page, "Smal Skärm", "smal")
    main = page.locator("main").last.bounding_box()
    check(page.locator(".dock-handle").bounding_box()["width"] <= main["x"], "flikrutan täcker inte flödet")

    check(not errors, f"inga JavaScript-fel {errors}")
    browser.close()
    print("ALLT GICK BRA")
