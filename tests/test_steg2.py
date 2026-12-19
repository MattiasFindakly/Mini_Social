"""Klickar igenom steg 2: inlägg med text och bild."""
from playwright.sync_api import expect, sync_playwright

from common import SHOTS, URL, check, status, vimmel
from bilder import file, png


with vimmel() as (db_file, uploads), sync_playwright() as p:
    check(status("/api/posts") == 401, "inlägg går inte att läsa utloggad")
    check(status("/api/posts", b"text=hej", {"Content-Type": "application/x-www-form-urlencoded"}) == 401,
          "det går inte att posta utloggad")

    browser = p.chromium.launch(channel="msedge", headless=True)
    context = browser.new_context(viewport={"width": 1280, "height": 900})
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda d: (errors.append("dialog: " + d.message), d.dismiss()))
    page.goto(URL)

    def register(name, username):
        page.click("#tab-register")
        form = page.locator("#register-form")
        form.locator("[name=name]").fill(name)
        form.locator("[name=username]").fill(username)
        form.locator("[name=password]").fill("hemligt123")
        form.locator("button").click()
        expect(page.locator("#app")).to_be_visible()

    register("Testa Testsson", "testare")
    posts = page.locator("#posts .post")
    box, error = page.locator("#post-form textarea"), page.locator("#post-form .error")
    expect(page.locator("#no-posts")).to_be_visible()
    expect(box).to_have_attribute("placeholder", "Vad händer, Testa Testsson?")

    page.click("#post-form .actions button:not([type=button])")
    expect(error).to_have_text("Skriv något eller välj en bild")
    box.fill("   \n  ")
    page.click("#post-form .actions button:not([type=button])")
    expect(error).to_have_text("Skriv något eller välj en bild")
    check(posts.count() == 0, "tomt inlägg nekas")

    box.fill("Första inlägget! 🎉\nRad två med åäö")
    page.click("#post-form .actions button:not([type=button])")
    expect(posts).to_have_count(1)
    expect(box).to_have_value("")
    expect(error).to_have_text("")
    expect(page.locator("#no-posts")).to_be_hidden()
    check(posts.first.locator(".post-text").inner_text() == "Första inlägget! 🎉\nRad två med åäö",
          "text, emoji och radbrytning visas rätt")
    expect(posts.first.locator(".muted")).to_have_text("@testare · just nu")

    with page.expect_file_chooser() as chooser:
        page.click("#post-form .pick-image")
    chooser.value.set_files(file("sol.png", png(900, 600)))
    expect(page.locator("#post-form .preview")).to_be_visible()
    page.click("#post-form .remove-image")
    expect(page.locator("#post-form .preview")).to_be_hidden()
    box.fill("Ångrade bilden")
    page.click("#post-form .actions button:not([type=button])")
    expect(posts).to_have_count(2)
    check(posts.first.locator("img:not(.avatar)").count() == 0, "borttagen bild följer inte med")

    page.set_input_files("#post-form input[type=file]", file("../../sol.png", png(900, 600)))
    box.fill("Solnedgång vid stranden 🌅")
    page.screenshot(path=SHOTS / "5-forhandsvisning.png")
    page.click("#post-form .actions button:not([type=button])")
    expect(posts).to_have_count(3)
    expect(page.locator("#post-form .preview")).to_be_hidden()
    image = posts.first.locator(".post-image")
    expect(image).to_have_js_property("naturalWidth", 900)
    src = image.get_attribute("src")
    response = page.request.get(URL + src)
    check(response.headers["content-type"] == "image/png"
          and response.headers["x-content-type-options"] == "nosniff", "bilden serveras säkert")
    check("sol" not in src and (uploads / src.removeprefix("/uploads/")).exists(), "bilden får ett slumpat filnamn")

    page.set_input_files("#post-form input[type=file]", file("bara.png", png(300, 200)))
    page.click("#post-form .actions button:not([type=button])")
    expect(posts).to_have_count(4)
    check(posts.first.locator(".post-text").count() == 0, "inlägg med bara bild funkar")

    page.set_input_files("#post-form input[type=file]", file("falsk.png", b"inte en bild"))
    box.fill("behåll mig")
    page.click("#post-form .actions button:not([type=button])")
    expect(error).to_have_text("Bilden måste vara JPG, PNG, GIF eller WEBP")
    expect(box).to_have_value("behåll mig")
    page.set_input_files("#post-form input[type=file]", file("stor.png", b"\x89PNG\r\n\x1a\n" + bytes(11 * 1024 * 1024)))
    expect(error).to_have_text("Bilden får vara högst 10 MB")
    expect(page.locator("#post-form .preview")).to_be_hidden()
    box.fill("")

    def api_post(text="", image=None):
        parts = {"text": text}
        if image:
            parts["image"] = image
        return page.request.post(URL + "/api/posts", multipart=parts)

    svg = b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>"
    check(api_post(image=file("x.svg", svg, "image/svg+xml")).status == 400, "SVG nekas")
    check(api_post(image=file("tom.png", b"")).status == 400, "tom fil nekas")
    check(api_post(image=file("s.png", b"\x89PNG\r\n\x1a\n" + bytes(11 * 1024 * 1024))).status == 413,
          "servern nekar för stor bild")
    check(len(list(uploads.iterdir())) == 2, "nekade filer sparas inte")

    for name, data, mime in [("a.jpg", b"\xff\xd8\xff\xe0test", "image/jpeg"),
                             ("a.gif", b"GIF89atest", "image/gif"),
                             ("a.webp", b"RIFF\x00\x00\x00\x00WEBPtest", "image/webp")]:
        r = api_post(image=file(name, data, "text/html"))
        served = page.request.get(URL + r.json()["image"]).headers["content-type"]
        check(r.status == 201 and served == mime, f"{mime} accepteras (avsändarens typ ignoreras)")

    check(api_post("x\r\n" * 2500).status == 201, "5000 tecken med radbrytningar går bra")
    check(api_post("x" * 5001).status == 400, "5001 tecken nekas")

    api_post("<img src=x onerror=alert(1)>")
    page.reload()
    expect(posts.first.locator(".post-text")).to_have_text("<img src=x onerror=alert(1)>")
    check(posts.first.locator("img:not(.avatar)").count() == 0, "HTML i inlägg visas som text")
    check(posts.count() == 9 and posts.last.locator(".post-text").inner_text().startswith("Första"),
          "nyast först, och allt finns kvar efter omladdning")

    # Utkast ska inte följa med till nästa användare
    box.fill("hemligt utkast")
    page.set_input_files("#post-form input[type=file]", file("u.png", png(50, 50)))
    page.click("#logout")
    register("Annan Person", "annan")
    page.click("#tab-explore")
    expect(box).to_have_value("")
    expect(page.locator("#post-form .preview")).to_be_hidden()
    expect(posts).to_have_count(9)
    check(True, "utkast rensas vid utloggning, andra ser inläggen")

    context.clear_cookies()
    box.fill("sessionen är borta")
    page.click("#post-form .actions button:not([type=button])")
    expect(page.locator("#auth")).to_be_visible()
    check(True, "utgången session skickar tillbaka till inloggningen")

    # Rent flöde för skärmbilden
    register("Lisa Lund", "lisa")
    api_post("Någon som vill fika? ☕")
    api_post("Kvällens himmel 🌅", file("k.png", png(900, 600)))
    page.reload()
    expect(posts.first.locator(".post-image")).to_have_js_property("naturalWidth", 900)
    page.screenshot(path=SHOTS / "6-flode.png")

    check(not errors, f"inga JavaScript-fel {errors}")
    browser.close()
    print("ALLT GICK BRA")
