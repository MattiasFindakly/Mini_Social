"""Klickar igenom steg 4: reaktioner, kommentarer och svar."""
from playwright.sync_api import expect, sync_playwright

from common import SHOTS, URL, check, status, vimmel
from bilder import file, png

EMOJIS = ["❤️", "😂", "😮", "😢", "🔥"]

with vimmel() as (db_file, uploads), sync_playwright() as p:
    check(status("/api/posts/1/comments") == 401, "kommentarer kräver inloggning")
    check(status("/api/posts/1/reaction", b'{"emoji":null}', {"Content-Type": "application/json"}) == 401,
          "reaktioner kräver inloggning")

    browser = p.chromium.launch(channel="msedge", headless=True)
    errors = []

    def new_user(name, username):
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: (errors.append("dialog: " + d.message), d.dismiss()))
        page.goto(URL)
        register(page, name, username)
        return page

    def register(page, name, username):
        page.click("#tab-register")
        form = page.locator("#register-form")
        form.locator("[name=name]").fill(name)
        form.locator("[name=username]").fill(username)
        form.locator("[name=password]").fill("hemligt123")
        form.locator("button").click()
        expect(page.locator("#app")).to_be_visible()

    def api(page, path, **kw):
        return getattr(page.request, "post" if kw else "get")(URL + "/api/" + path, **kw)

    me = new_user("Testa Testsson", "testare")
    lisa = new_user("Lisa Lund", "lisa")
    lisa.click("#tab-explore")
    first = api(me, "posts", multipart={"text": "Ananas på pizza?"}).json()["id"]
    second = api(me, "posts", multipart={"text": "Annat inlägg", "image": file("s.png", png(900, 400))}).json()["id"]
    me.reload()

    post = me.locator("#posts .post").nth(1)
    bar = post.locator(".post-actions .reaction")
    expect(bar).to_have_text(EMOJIS)
    for emoji in EMOJIS:
        bar.filter(has_text=emoji).click()
        expect(post.locator(".post-actions .reaction.mine")).to_have_text(f"{emoji} 1")
        expect(bar).to_have_text([f"{e} 1" if e == emoji else e for e in EMOJIS])
    bar.filter(has_text="🔥").click()
    expect(post.locator(".post-actions .reaction.mine")).to_have_count(0)
    expect(bar).to_have_text(EMOJIS)
    check(True, "alla fem går att välja, en i taget, och ta bort")

    bar.filter(has_text="❤️").click()
    api(lisa, f"posts/{first}/reaction", data={"emoji": "❤️"})
    me.reload()
    expect(post.locator(".post-actions .reaction.mine")).to_have_text("❤️ 2")
    lisa.reload()
    lisa_bar = lisa.locator("#posts .post").nth(1).locator(".post-actions .reaction")
    lisa_bar.filter(has_text="❤️").click()
    lisa_bar.filter(has_text="😂").click()
    expect(lisa_bar).to_have_text(["❤️ 1", "😂 1", "😮", "😢", "🔥"])
    check(True, "räknar flera personer och sparas")
    check(api(me, f"posts/{first}/reaction", data={"emoji": "💩"}).status == 400, "okänd emoji nekas")
    check(api(me, "posts/999/reaction", data={"emoji": "❤️"}).status == 404, "reaktion på saknat inlägg nekas")
    check(api(me, "comments/999/reaction", data={"emoji": "❤️"}).status == 404, "reaktion på saknad kommentar nekas")

    # Kommentarer
    toggle, section = post.locator(".comment-toggle"), post.locator(".comments")
    expect(toggle).to_have_text("💬 Kommentera")
    expect(section).to_be_hidden()
    toggle.click()
    form = section.locator(":scope > .comment-form")
    box = form.locator("[name=text]")
    expect(box).to_be_focused()
    box.press("Enter")
    expect(form.locator(".error")).to_have_text("Skriv något eller välj en bild")
    box.fill("Ananas hör hemma på pizza 🍕")
    box.press("Enter")
    threads = section.locator(".thread")
    expect(threads).to_have_count(1)
    expect(box).to_have_value("")
    expect(toggle).to_have_text("💬 1 kommentar")

    api(lisa, f"posts/{first}/comments", multipart={"text": "Absolut inte!!"})
    with me.expect_file_chooser() as chooser:
        form.locator(".pick-image").click()
    chooser.value.set_files(file("p.png", png(400, 300)))
    expect(form.locator(".preview")).to_be_visible()
    form.locator(".remove-image").click()
    expect(form.locator(".preview")).to_be_hidden()
    form.locator("input[type=file]").set_input_files(file("p.png", png(400, 300)))
    form.get_by_role("button", name="Skicka").click()
    expect(threads).to_have_count(2)
    expect(threads.last.locator(".comment-image")).to_have_js_property("naturalWidth", 400)
    expect(form.locator(".preview")).to_be_hidden()
    check(True, "kommentera med text, Enter och bild")

    me.reload()
    expect(toggle).to_have_text("💬 3 kommentarer")
    toggle.click()
    expect(threads).to_have_count(3)
    expect(threads.locator(".comment-name")).to_have_text(["Testa Testsson", "Lisa Lund", "Testa Testsson"])
    toggle.click()
    expect(section).to_be_hidden()
    toggle.click()
    expect(threads).to_have_count(3)
    check(True, "kommentarer i ordning, går att fälla ihop")

    # Svar
    lisas = threads.nth(1)
    reply_box = lisas.locator(".comment-form [name=text]")
    lisas.get_by_role("button", name="Svara").click()
    expect(reply_box).to_have_attribute("placeholder", "Svara Lisa Lund…")
    expect(reply_box).to_have_value("")
    expect(reply_box).to_be_focused()
    reply_box.fill("Jo, det är gott!")
    reply_box.press("Enter")
    expect(lisas.locator(".replies .comment")).to_have_count(1)
    expect(lisas.locator(".comment-form")).to_have_count(0)
    expect(toggle).to_have_text("💬 4 kommentarer")

    reply_id = api(me, f"posts/{first}/comments").json()[1]["replies"][0]["id"]
    lisa_thread_id = api(me, f"posts/{first}/comments").json()[1]["id"]
    r = api(lisa, f"posts/{first}/comments", multipart={"text": "Du har fel", "parent_id": str(reply_id)}).json()
    check(r["parent_id"] == lisa_thread_id, "svar på ett svar hamnar i samma tråd")
    me.reload()
    toggle.click()
    expect(lisas.locator(".replies .comment")).to_have_count(2)
    lisas.locator(".replies .comment").nth(1).get_by_role("button", name="Svara").click()
    expect(reply_box).to_have_value("@lisa ")
    lisas.locator(":scope > .comment").get_by_role("button", name="Svara").click()
    expect(reply_box).to_have_value("")
    expect(lisas.locator(".comment-form")).to_have_count(1)
    lisas.locator(".replies .comment").nth(1).get_by_role("button", name="Svara").click()
    reply_box.press("End")
    reply_box.press_sequentially("aldrig i livet 😤")
    lisas.locator(".comment-form input[type=file]").set_input_files(file("r.png", png(300, 200)))
    lisas.locator(".comment-form").get_by_role("button", name="Skicka").click()
    expect(lisas.locator(".replies .comment")).to_have_count(3)
    expect(lisas.locator(".replies .comment-text").last).to_have_text("@lisa aldrig i livet 😤")
    expect(lisas.locator(".replies .comment-image")).to_have_js_property("naturalWidth", 300)
    check(True, "svara med @namn och bild")

    check(api(me, f"posts/{second}/comments", multipart={"text": "x", "parent_id": str(lisa_thread_id)}).status == 404,
          "svar kan inte kopplas till fel inlägg")
    check(api(me, "posts/999/comments", multipart={"text": "x"}).status == 404, "kommentar på saknat inlägg nekas")
    check(api(me, f"posts/{second}/comments", multipart={"text": "x" * 1001}).status == 400, "1001 tecken nekas")

    # Reaktioner på kommentarer
    comment = lisas.locator(":scope > .comment")
    chips = comment.locator(".reaction")
    expect(chips).to_have_count(0)
    comment.get_by_role("button", name="Reagera").click()
    expect(chips).to_have_text(EMOJIS)
    chips.filter(has_text="🔥").click()
    expect(chips).to_have_text(["🔥 1"])
    expect(comment.locator(".reaction.mine")).to_have_count(1)
    lisa.reload()
    lisa.locator("#posts .post").nth(1).locator(".comment-toggle").click()
    lisa_chips = lisa.locator(".thread").nth(1).locator(":scope > .comment .reaction")
    expect(lisa_chips).to_have_text(["🔥 1"])
    lisa_chips.click()
    expect(lisa_chips).to_have_text(["🔥 2"])
    lisa_chips.click()
    expect(lisa_chips).to_have_text(["🔥 1"])
    comment.locator(".reaction").click()
    expect(chips).to_have_count(0)
    comment.get_by_role("button", name="Reagera").click()
    chips.filter(has_text="😂").click()
    me.reload()
    toggle.click()
    expect(chips).to_have_text(["😂 1"])
    check(True, "reagera på kommentarer och svar")
    me.locator(".thread").nth(1).locator(".replies .comment").first.get_by_role("button", name="Reagera").click()
    me.locator(".replies .reaction").filter(has_text="😮").click()
    post.scroll_into_view_if_needed()
    me.screenshot(path=SHOTS / "14-kommentarer.png", full_page=True)

    api(lisa, f"posts/{second}/comments", multipart={"text": "<img src=x onerror=alert(1)>\nrad två"})
    me.reload()
    newest = me.locator("#posts .post").first
    newest.locator(".comment-toggle").click()
    expect(newest.locator(".comment-text")).to_have_text("<img src=x onerror=alert(1)>\nrad två", use_inner_text=True)
    check(newest.locator(".comment-text img").count() == 0, "HTML i kommentarer visas som text")

    # Profilsidan och utloggning
    me.click("#me-link")
    mine = me.locator("#profile-posts .post").nth(1)
    expect(mine.locator(".comment-toggle")).to_have_text("💬 6 kommentarer")
    mine.locator(".comment-toggle").click()
    expect(mine.locator(".thread")).to_have_count(3)
    mine.locator(".comments > .comment-form [name=text]").fill("från profilen")
    mine.locator(".comments > .comment-form [name=text]").press("Enter")
    expect(mine.locator(".thread")).to_have_count(4)
    check(True, "kommentarer funkar även på profilsidan")
    me.click("#logout")
    register(me, "Ny Person", "nyperson")
    me.click("#tab-explore")
    expect(me.locator(".comments:visible")).to_have_count(0)
    expect(me.locator("#posts .reaction.mine")).to_have_count(0)

    post.locator(".comment-toggle").click()
    box.fill("sessionen är borta")
    me.context.clear_cookies()
    box.press("Enter")
    expect(me.locator("#auth")).to_be_visible()
    check(True, "utgången session skickar till inloggningen")

    check(not errors, f"inga JavaScript-fel {errors}")
    browser.close()
    print("ALLT GICK BRA")
