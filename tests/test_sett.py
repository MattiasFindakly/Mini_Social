"""Händelser: mörk ring när allt är sett, och bara det nya visas."""
from playwright.sync_api import expect, sync_playwright

from common import SHOTS, URL, check, status, vimmel

LIGHT = "linear-gradient"
DARK = "rgb(111, 106, 133)"

with vimmel() as (db_file, uploads), sync_playwright() as p:
    check(status("/api/stories/1/view", data=b"") == 401, "att markera som sedd kräver inloggning")
    browser = p.chromium.launch(channel="msedge", headless=True)
    errors = []

    def sign_up(username, name):
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: d.accept())
        page.goto(URL + "/#/upptack")
        page.click("#tab-register")
        form = page.locator("#register-form")
        form.locator("[name=name]").fill(name)
        form.locator("[name=username]").fill(username)
        form.locator("[name=password]").fill("hemligt123")
        form.locator("button").click()
        expect(page.locator("#app")).to_be_visible()
        page.click("#tab-explore")
        return page

    def post_story(page, text):
        r = page.request.post(URL + "/api/stories", multipart={"text": text})
        assert r.status == 201

    def circle(page, name):
        return page.locator("#stories .story", has_text=name)

    def ring(page, name):
        return circle(page, name).locator(".ring").evaluate(
            "e => getComputedStyle(e).backgroundImage + ' ' + getComputedStyle(e).backgroundColor")

    def open_circle(page, name):
        circle(page, name).click()
        expect(page.locator("#viewer")).to_be_visible()

    def close(page):
        page.keyboard.press("Escape")
        expect(page.locator("#viewer")).to_be_hidden()

    one, two = sign_up("ett", "Profil Ett"), sign_up("tva", "Profil Två")
    text, bars = two.locator("#viewer-text"), two.locator("#viewer-progress span")

    post_story(one, "första")
    two.reload()
    expect(circle(two, "Profil Ett")).to_have_class("story")
    check(LIGHT in ring(two, "Profil Ett"), "ny händelse har ljus ring")
    open_circle(two, "Profil Ett")
    expect(text).to_have_text("första")
    close(two)
    expect(circle(two, "Profil Ett")).to_have_class("story seen")
    check(DARK in ring(two, "Profil Ett") and LIGHT not in ring(two, "Profil Ett"), "sedd: mörkare ring")
    two.screenshot(path=SHOTS / "22-sedd.png")
    two.reload()
    expect(circle(two, "Profil Ett")).to_have_class("story seen")
    check(True, "sedd även efter omladdning")

    post_story(one, "andra")
    two.reload()
    expect(circle(two, "Profil Ett")).to_have_class("story")
    two.screenshot(path=SHOTS / "23-ny-igen.png")
    open_circle(two, "Profil Ett")
    expect(text).to_have_text("andra")
    expect(bars).to_have_count(1)
    two.click("#viewer-prev")
    expect(text).to_have_text("andra")
    two.click("#viewer-next")
    expect(two.locator("#viewer")).to_be_hidden()
    expect(circle(two, "Profil Ett")).to_have_class("story seen")
    check(True, "ny händelse: ljus ring igen och bara det nya visas")

    open_circle(two, "Profil Ett")
    expect(bars).to_have_count(2)
    expect(text).to_have_text("första")
    two.click("#viewer-next")
    expect(text).to_have_text("andra")
    close(two)
    check(True, "allt sett: klick visar alla igen")

    post_story(one, "tredje")
    post_story(one, "fjärde")
    two.reload()
    open_circle(two, "Profil Ett")
    expect(bars).to_have_count(2)
    expect(text).to_have_text("tredje")
    close(two)
    expect(circle(two, "Profil Ett")).to_have_class("story")
    open_circle(two, "Profil Ett")
    expect(text).to_have_text("fjärde")
    expect(bars).to_have_count(1)
    close(two)
    expect(circle(two, "Profil Ett")).to_have_class("story seen")
    check(True, "ringen blir mörk först när allt är sett")

    one.reload()
    expect(circle(one, "Din händelse")).to_have_class("story")
    open_circle(one, "Din händelse")
    expect(one.locator("#viewer-progress span")).to_have_count(4)
    for _ in range(4):
        one.click("#viewer-next")
    expect(one.locator("#viewer")).to_be_hidden()
    expect(circle(one, "Din händelse")).to_have_class("story seen")
    check(True, "var och en har sitt eget sett, och egen ring fungerar likadant")

    three = sign_up("tre", "Profil Tre")
    post_story(three, "treans")
    two.reload()
    open_circle(two, "Profil Tre")
    close(two)
    post_story(one, "femte")
    two.reload()
    expect(two.locator("#stories .story-name")).to_have_text(["Din händelse", "Profil Ett", "Profil Tre"])
    open_circle(two, "Profil Ett")
    expect(text).to_have_text("femte")
    two.click("#viewer-next")
    expect(two.locator("#viewer")).to_be_hidden()
    check(True, "bläddringen går inte vidare till redan sedda")

    post_story(one, "sjätte")
    post_story(three, "treans andra")
    two.reload()
    open_circle(two, "Profil Tre")
    expect(text).to_have_text("treans andra")
    two.click("#viewer-next")
    expect(text).to_have_text("sjätte")
    close(two)
    check(True, "men den går vidare till andras nya")

    before = one.request.get(URL + "/api/stories").json()[-1]
    check(two.request.post(URL + "/api/stories/999999/view").status == 200, "okänd händelse ger inget fel")
    open_circle(one, "Din händelse")
    one.click("#viewer-delete")
    expect(one.locator("#viewer")).to_be_hidden()
    check(True, "egen händelse går att ta bort även när andra sett den")

    post_story(three, "näst sista")
    post_story(three, "sista")
    two.reload()
    open_circle(two, "Profil Tre")
    expect(bars).to_have_count(2)
    two.context.clear_cookies()
    two.click("#viewer-next")  # försöker markera nästa som sedd och får 401
    expect(two.locator("#auth")).to_be_visible()
    expect(two.locator("#viewer")).to_be_hidden()
    two.wait_for_timeout(300)
    check(not errors, f"inga JavaScript-fel, inte heller när inloggningen går ut {errors}")
    browser.close()
    print("ALLT GICK BRA")
