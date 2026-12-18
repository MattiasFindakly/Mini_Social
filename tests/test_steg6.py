"""Buggen med bygg vidare, vänner, bara vänner, och tillägg ovanför originalet."""
from playwright.sync_api import expect, sync_playwright

from common import SHOTS, URL, check, status, vimmel
from bilder import file, png

with vimmel() as (db_file, uploads), sync_playwright() as p:
    check(status("/api/friend-requests") == 401, "vänförfrågningar kräver inloggning")
    browser = p.chromium.launch(channel="msedge", headless=True)
    errors, confirm = [], {"accept": True}

    def new_page():
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))

        def on_dialog(d):
            if d.type != "confirm":
                errors.append("dialog: " + d.message)
            d.accept() if confirm["accept"] else d.dismiss()

        page.on("dialog", on_dialog)
        page.goto(URL)
        return page

    def sign_in(page, username, name=None):
        tab, form_id = ("#tab-register", "#register-form") if name else ("#tab-login", "#login-form")
        page.click(tab)
        form = page.locator(form_id)
        if name:
            form.locator("[name=name]").fill(name)
        form.locator("[name=username]").fill(username)
        form.locator("[name=password]").fill("hemligt123")
        form.locator("button").click()
        expect(page.locator("#app")).to_be_visible()

    def api(page, path, method="get", **kw):
        return getattr(page.request, method)(URL + "/api/" + path, **kw)

    # ---- Buggen: samma webbläsare, byter konto ----
    one = new_page()
    sign_in(one, "anna", "Anna Ek")
    one.click("#logout")
    sign_in(one, "bob", "Bo Berg")
    one.click("#logout")
    sign_in(one, "anna")
    composer = one.locator("#post-form")
    composer.locator("textarea").fill("Hej")
    composer.get_by_role("button", name="Publicera").click()
    select = one.locator("#posts .extend-row select")
    expect(select).to_have_value("none")
    select.select_option("all")
    expect(one.locator("#posts .saved")).to_have_text("Sparat ✓")
    one.click("#logout")
    sign_in(one, "bob")
    one.click("#tab-explore")
    expect(one.locator("#posts .add-on")).to_have_count(1)
    expect(one.locator("#posts .extend-row")).to_have_count(0)
    one.click("#logout")
    sign_in(one, "anna")
    expect(select).to_have_value("all")
    check(True, "valet på inlägget sparas även när man byter konto")
    one.click("#posts .delete")
    expect(one.locator("#posts .post")).to_have_count(0)

    # ---- Vänner ----
    anna, bo, cia = one, new_page(), new_page()
    sign_in(bo, "bob")
    sign_in(cia, "cia", "<img src=x onerror=alert(1)>")
    buttons = anna.locator("#profile-friendship")
    badge = bo.locator(".dock-handle .badge")
    anna.goto(URL + "/#/u/bob")
    expect(anna.locator("#friends-title")).to_have_text("Vänner (0)")
    buttons.get_by_role("button", name="➕ Lägg till vän").click()
    expect(buttons).to_contain_text("Vänförfrågan skickad")
    buttons.get_by_role("button", name="Ångra").click()
    expect(buttons.get_by_role("button", name="➕ Lägg till vän")).to_be_visible()
    buttons.get_by_role("button", name="➕ Lägg till vän").click()
    expect(buttons).to_contain_text("Vänförfrågan skickad")

    expect(badge).to_be_hidden()
    bo.reload()
    expect(badge).to_have_text("1")

    def notifications(page):
        page.hover(".dock-handle")
        page.click("#dock [data-panel=notifications]")

    notifications(bo)
    request = bo.locator("#request-list .request")
    expect(request).to_contain_text("Anna Ek")
    bo.screenshot(path=SHOTS / "17-forfragan.png")
    request.get_by_role("button", name="Neka").click()
    expect(request).to_have_count(0)
    expect(badge).to_be_hidden()
    expect(bo.locator("#drawer")).to_be_visible()
    anna.reload()
    buttons.get_by_role("button", name="➕ Lägg till vän").click()
    expect(buttons).to_contain_text("Vänförfrågan skickad")
    bo.click("#drawer-close")
    notifications(bo)
    request.get_by_role("link").click()
    expect(bo.locator("#profile-name")).to_have_text("Anna Ek")
    expect(bo.locator("#drawer")).to_be_hidden()
    bo.locator("#profile-friendship").get_by_role("button", name="Acceptera").click()
    expect(bo.locator("#profile-friendship")).to_contain_text("✓ Vänner")
    expect(badge).to_be_hidden()
    expect(bo.locator("#friend-list")).to_contain_text("Bo Berg")
    expect(bo.locator("#friends-title")).to_have_text("Vänner (1)")
    anna.reload()
    expect(buttons).to_contain_text("✓ Vänner")
    expect(anna.locator("#friend-list")).to_contain_text("Anna Ek")
    check(True, "fråga, ångra, neka och acceptera")

    confirm["accept"] = False
    buttons.get_by_role("button", name="Ta bort vän").click()
    expect(buttons).to_contain_text("✓ Vänner")
    confirm["accept"] = True
    buttons.get_by_role("button", name="Ta bort vän").click()
    expect(buttons.get_by_role("button", name="➕ Lägg till vän")).to_be_visible()
    expect(anna.locator("#friends-title")).to_have_text("Vänner (0)")
    check(True, "ta bort vän (med fråga)")

    check(api(anna, "friends/anna", "post", data={}).status == 400, "inte vän med sig själv")
    check(api(anna, "friends/finnsinte", "post", data={}).status == 404, "okänd användare")
    check(api(anna, "friends/cia", "post", data={}).json()["friend_status"] == "sent"
          and api(anna, "friends/cia", "post", data={}).json()["friend_status"] == "sent",
          "två förfrågningar blir inte vänskap")
    check(api(cia, "friends/anna", "post", data={}).json()["friend_status"] == "friends",
          "frågar båda blir de vänner")
    api(anna, "friends/cia", "delete")
    api(cia, "friends/anna", "post", data={})
    anna.reload()
    notifications(anna)
    expect(anna.locator("#request-list strong")).to_have_text("<img src=x onerror=alert(1)>")
    check(anna.locator("#request-list strong img").count() == 0, "HTML i namn visas som text")
    anna.locator("#request-list").get_by_role("button", name="Neka").click()
    expect(anna.locator("#request-list .request")).to_have_count(0)

    # ---- Bara vänner får bygga vidare ----
    anna.click("#home-link")
    composer.locator("textarea").fill("Originalet: vår sommarsaga")
    composer.locator("input[type=file]").set_input_files(file("o.png", png(600, 500)))
    composer.locator("select").select_option("friends")
    composer.get_by_role("button", name="Publicera").click()
    post = anna.locator("#posts .post").first
    expect(post.locator(".extend-row select")).to_have_value("friends")
    post_id = api(anna, "posts").json()[0]["id"]

    bo.click("#home-link")
    bo.click("#tab-explore")
    bo.reload()
    theirs = bo.locator("#posts .post").first
    expect(theirs.locator(".muted").first).to_contain_text("öppet för vänner")
    expect(theirs.locator(".add-on")).to_have_count(0)
    check(api(bo, f"posts/{post_id}/additions", "post", multipart={"text": "x"}).status == 403,
          "den som inte är vän kan inte bygga vidare")
    api(bo, "friends/anna", "post", data={})
    check(api(bo, f"posts/{post_id}/additions", "post", multipart={"text": "x"}).status == 403,
          "en obesvarad förfrågan räcker inte")
    anna.reload()
    notifications(anna)
    anna.locator("#request-list").get_by_role("button", name="Acceptera").click()
    expect(anna.locator("#request-list .request")).to_have_count(0)
    anna.click("#drawer-close")

    bo.reload()
    original_box = theirs.locator(".original")
    expect(original_box).to_have_css("padding-top", "0px")
    big = theirs.locator(".post-image").bounding_box()
    theirs.locator(".add-on").click()
    form = theirs.locator(".addition-form")
    form.locator("textarea").fill("Första tillägget, av Bo")
    form.get_by_role("button", name="Lägg till").click()
    expect(theirs.locator(".addition")).to_have_count(1)
    expect(original_box).to_have_css("padding-top", "14px")
    addition = theirs.locator(".addition").bounding_box()
    check(addition["y"] + addition["height"] <= original_box.bounding_box()["y"], "tillägget ligger ovanför originalet")
    small = theirs.locator(".post-image").bounding_box()
    check(small["height"] <= 220 < big["height"] and small["width"] < big["width"], "originalet blir mindre")
    theirs.locator(".add-on").click()
    form.locator("textarea").fill("Andra tillägget, nyare")
    form.locator("input[type=file]").set_input_files(file("t.png", png(300, 200)))
    form.get_by_role("button", name="Lägg till").click()
    expect(theirs.locator(".addition .post-text")).to_have_text(["Andra tillägget, nyare", "Första tillägget, av Bo"])
    anna.reload()
    expect(post.locator(".addition .post-text")).to_have_text(["Andra tillägget, nyare", "Första tillägget, av Bo"])
    check(True, "vänner kan bygga vidare, nyast överst, även efter omladdning")
    anna.screenshot(path=SHOTS / "18-tillagg-overst.png", full_page=True)

    post.locator(".edit").click()
    anna.locator("#edit-form textarea").fill("Originalet, ändrat")
    anna.locator("#edit-form").get_by_role("button", name="Spara").click()
    expect(post.locator(".original .post-text")).to_have_text("Originalet, ändrat")
    expect(post.locator(".addition")).to_have_count(2)
    expect(post.locator(".extend-row select")).to_have_value("friends")
    check(True, "ändra originalet rör inte tilläggen eller valet")

    cia.click("#tab-explore")
    cia.reload()
    expect(cia.locator("#posts .post").first.locator(".add-on")).to_have_count(0)
    expect(cia.locator("#posts .post").first.locator(".addition")).to_have_count(2)

    anna.click("#me-link")
    expect(anna.locator("#profile-posts .addition")).to_have_count(2)
    anna.locator("#friend-list .person").click()
    expect(anna.locator("#profile-name")).to_have_text("Bo Berg")
    anna.click("#me-link")
    expect(anna.locator("#profile-name")).to_have_text("Anna Ek")
    expect(anna.locator("#profile")).to_be_visible()
    expect(anna.locator("#friend-list .person")).to_have_count(1)
    anna.screenshot(path=SHOTS / "19-profil-vanner.png")

    api(anna, "friends/bob", "delete")
    bo.reload()
    expect(theirs.locator(".add-on")).to_have_count(0)
    expect(theirs.locator(".addition")).to_have_count(2)
    check(api(bo, f"posts/{post_id}/additions", "post", multipart={"text": "x"}).status == 403,
          "efter avslutad vänskap går det inte längre, men gamla tillägg står kvar")
    for left in (1, 0):
        theirs.locator(".addition").first.get_by_role("button", name="Ta bort").click()
        expect(theirs.locator(".addition")).to_have_count(left)
    expect(theirs.locator(".addition")).to_have_count(0)
    expect(original_box).to_have_css("padding-top", "0px")
    check(True, "utan tillägg blir originalet stort igen")

    check(api(bo, f"posts/{post_id}/extend", "put", data={"extend": "all"}).status == 403, "bara ägaren ändrar valet")
    bo.click("#logout")
    expect(badge).to_be_hidden()
    check(not errors, f"inga JavaScript-fel {errors}")
    browser.close()
    print("ALLT GICK BRA")
