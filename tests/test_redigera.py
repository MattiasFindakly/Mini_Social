"""Händelseredigeraren: text, emojis, färger, bild, mus och det som publiceras."""
from playwright.sync_api import expect, sync_playwright

from common import SHOTS, URL, check, vimmel
from bilder import file, png

GREEN, RED, WHITE, LILA, SUN = (0, 255, 0), (255, 0, 0), (255, 255, 255), (124, 77, 255), (255, 214, 90)

# Var på duken finns en viss färg?
BBOX = """([c, tol]) => {
  const canvas = document.querySelector('#story-canvas');
  const d = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data;
  let x1 = 1e9, y1 = 1e9, x2 = -1, y2 = -1, n = 0;
  for (let i = 0; i < d.length; i += 4) {
    if (Math.abs(d[i] - c[0]) <= tol && Math.abs(d[i+1] - c[1]) <= tol && Math.abs(d[i+2] - c[2]) <= tol) {
      const x = (i / 4) % canvas.width, y = Math.floor(i / 4 / canvas.width);
      n++; x1 = Math.min(x1, x); y1 = Math.min(y1, y); x2 = Math.max(x2, x); y2 = Math.max(y2, y);
    }
  }
  return n ? {x1, y1, x2, y2, n, w: x2 - x1, h: y2 - y1, cx: (x1 + x2) / 2, cy: (y1 + y2) / 2} : null;
}"""

with vimmel() as (db_file, uploads), sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    context = browser.new_context(viewport={"width": 1280, "height": 800})
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "401" not in m.text else None)
    page.goto(URL)
    page.click("#tab-register")
    reg = page.locator("#register-form")
    reg.locator("[name=name]").fill("Rita Rit")
    reg.locator("[name=username]").fill("rita")
    reg.locator("[name=password]").fill("hemligt123")
    reg.locator("button").click()
    expect(page.locator("#app")).to_be_visible()

    canvas, dialog = page.locator("#story-canvas"), page.locator("#story-dialog")
    textarea, selected = page.locator("#story-text"), page.locator("#story-selected")
    color_row, fill_row = page.locator("#story-color-row"), page.locator("#story-fill-row")
    fill = page.locator("#story-fill")

    def pixel(x, y):
        return tuple(canvas.evaluate(
            "(c, p) => Array.from(c.getContext('2d').getImageData(p[0], p[1], 1, 1).data).slice(0, 3)", [x, y]))

    def near(a, b, tol=4):
        return all(abs(i - j) <= tol for i, j in zip(a, b))

    def bbox(color, tol=4):
        return page.evaluate(BBOX, [list(color), tol])

    def screen(point):
        r = canvas.bounding_box()
        return r["x"] + point[0] * r["width"] / 720, r["y"] + point[1] * r["height"] / 1280

    def drag(start, end):
        page.mouse.move(*screen(start))
        page.mouse.down()
        page.mouse.move(*screen(end), steps=8)
        page.mouse.up()

    def tap(point):
        page.mouse.click(*screen(point))

    def custom(name, value):
        page.get_by_label(name).fill(value)

    def handle():
        white = bbox(WHITE, 2)
        return white["x2"] - 17, white["y2"] - 17

    def emoji(sign):
        page.locator("#story-emojis button", has_text=sign).click()

    page.click(".add-story")
    expect(dialog).to_be_visible()
    expect(selected).to_be_hidden()
    check(near(pixel(10, 10), LILA), "tom duk med lila bakgrund")
    page.get_by_role("button", name="Lägg ut").click()
    expect(dialog.locator(".error")).to_have_text("Lägg till text, en emoji eller en bild")
    custom("Egen bakgrundsfärg", "#00ff00")
    check(near(pixel(10, 10), GREEN) and near(pixel(700, 1270), GREEN), "egen bakgrundsfärg")
    page.locator("#story-backgrounds .swatch").nth(1).click()
    check(near(pixel(10, 10), (0, 0, 0)), "färdig bakgrundsfärg")
    custom("Egen bakgrundsfärg", "#00ff00")

    # Text
    page.get_by_role("button", name="Aa Text").click()
    expect(textarea).to_be_focused()
    expect(dialog.locator(".error")).to_be_empty()
    textarea.press_sequentially("HEJx")
    textarea.press("Backspace")
    expect(textarea).to_have_value("HEJ")
    custom("Egen textfärg", "#ff0000")
    start = bbox(RED)
    check(abs(start["cx"] - 360) < 20 and abs(start["cy"] - 440) < 25, "röd text mitt på duken")
    check(bbox(WHITE, 2) is not None, "markerad text har ram och handtag")
    tap((100, 1200))
    expect(selected).to_be_hidden()
    check(bbox(WHITE, 2) is None, "klick bredvid avmarkerar")

    drag((start["cx"], start["cy"]), (220, 900))
    moved = bbox(RED)
    check(abs(moved["cx"] - 220) < 15 and abs(moved["cy"] - 900) < 20, "texten dras med musen")
    expect(textarea).to_have_value("HEJ")

    hx, hy = handle()
    cx, cy = 220, 900
    drag((hx, hy), (cx + (hx - cx) * 2, cy + (hy - cy) * 2))
    big = bbox(RED)
    check(1.7 < big["w"] / moved["w"] < 2.3 and abs(big["cx"] - 220) < 15, "handtaget gör texten större")
    hx, hy = handle()
    drag((hx, hy), (cx + (hx - cx) * 0.5, cy + (hy - cy) * 0.5))
    check(0.8 < bbox(RED)["w"] / moved["w"] < 1.2, "och mindre igen")

    textarea.fill("HEJ\nHEJ")
    check(bbox(RED)["h"] > moved["h"] * 2, "flera rader")
    textarea.fill("det här är en väldigt lång mening som måste brytas på flera rader för att få plats")
    long = bbox(RED)
    check(long["w"] <= 720 * 0.92 and long["h"] > 200, "lång text radbryts")
    textarea.fill("HEJ")
    page.locator("#story-text-colors .swatch").nth(1).click()
    check(bbox(RED) is None and bbox((0, 0, 0)) is not None, "färdig textfärg")
    expect(page.locator("#story-text-colors .swatch").nth(1)).to_have_class("swatch active")
    custom("Egen textfärg", "#ff0000")

    page.get_by_role("button", name="Aa Text").click()
    tap((650, 1200))
    check(bbox(RED)["y1"] > 700 and near(pixel(360, 530), GREEN), "tom text försvinner")

    # Emojis
    emoji("🔥")
    expect(textarea).to_be_hidden()
    expect(color_row).to_be_hidden()
    expect(selected).to_be_visible()
    check(any(not near(pixel(360, y), GREEN, 30) for y in range(480, 580, 8)), "emoji ritas")
    drag((360, 530), (560, 250))
    check(near(pixel(360, 530), GREEN) and any(not near(pixel(560, y), GREEN, 30) for y in range(210, 300, 8)),
          "emoji dras till valfri plats")
    canvas.press("Delete")
    check(all(near(pixel(560, y), GREEN) for y in range(180, 330, 10)), "Delete tar bort emojin")
    emoji("🐶")
    page.locator("#story-remove").click()
    expect(selected).to_be_hidden()
    check(all(near(pixel(360, y), GREEN) for y in range(470, 600, 10)), "Ta bort-knappen")
    check(bbox(RED) is not None, "texten är kvar")

    # Bild
    page.locator("#story-file").set_input_files(file("b.png", png(600, 500)))
    expect(fill_row).to_be_visible()
    expect(fill).not_to_be_checked()
    expect(color_row).to_be_hidden()
    check(near(pixel(360, 700), SUN, 8) and near(pixel(360, 100), GREEN), "hela bilden syns mitt på duken")
    drag((650, 420), (650, 620))
    check(near(pixel(360, 440), GREEN) and near(pixel(360, 900), SUN, 8), "bilden dras med musen")
    hx, hy = handle()
    drag((hx, hy), (360 + (hx - 360) * 0.5, 840 + (hy - 840) * 0.5))
    check(near(pixel(60, 840), GREEN) and near(pixel(360, 870), SUN, 8), "handtaget gör bilden mindre")

    corners = [(2, 2), (717, 2), (2, 1277), (717, 1277)]
    fill.check()
    check(all(not near(pixel(*c), GREEN, 30) for c in corners), "bilden fyller hela bakgrunden")
    drag((360, 700), (500, 900))
    check(all(not near(pixel(*c), GREEN, 30) for c in corners), "går att flytta, bakgrunden täcker ändå")
    hx, hy = handle()
    drag((hx, hy), (500, 900))
    check(all(not near(pixel(*c), GREEN, 30) for c in corners), "krymper man bilden syns ingen glipa")
    fill.uncheck()
    check(near(pixel(360, 100), GREEN) and near(pixel(360, 700), SUN, 8), "avbockad: hela bilden igen")
    check(bbox(RED) is not None, "texten ligger ovanpå bilden")

    # Det som publiceras
    page.get_by_role("button", name="Lägg ut").click()
    expect(dialog).to_be_hidden()
    own = page.locator("#stories .story").first
    expect(own).to_have_class("story")
    url = page.request.get(URL + "/api/stories").json()[0]["stories"][0]["image"]
    result = page.evaluate("""async (url) => {
      const img = new Image(); img.src = url; await img.decode();
      const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
      const x = c.getContext('2d'); x.drawImage(img, 0, 0);
      const d = x.getImageData(0, 0, c.width, c.height).data;
      let white = 0, red = 0;
      for (let i = 0; i < d.length; i += 4) {
        if (d[i] > 235 && d[i+1] > 235 && d[i+2] > 235) white++;
        if (d[i] > 230 && d[i+1] < 30 && d[i+2] < 30) red++;
      }
      return {w: img.width, h: img.height, white, red, corner: Array.from(x.getImageData(5, 5, 1, 1).data)};
    }""", url)
    check(url.endswith(".jpg") and (result["w"], result["h"]) == (720, 1280), "publiceras som 720×1280-bild")
    check(near(result["corner"], GREEN, 12) and result["red"] > 500, "bakgrund och text är med")
    check(result["white"] == 0, "markeringsramen är inte med på bilden")

    # Ny händelse börjar tom; en snygg att titta på
    page.click(".add-story")
    expect(selected).to_be_hidden()
    check(near(pixel(10, 10), LILA) and near(pixel(360, 700), LILA), "nästa händelse börjar tom")
    page.locator("#story-file").set_input_files(file("b.png", png(600, 500)))
    expect(fill_row).to_be_visible()
    page.get_by_role("button", name="Aa Text").click()
    textarea.fill("Fredag äntligen!")
    drag((360, 530), (360, 230))
    emoji("🎉")
    drag((360, 530), (580, 1050))
    emoji("😎")
    drag((360, 620), (170, 1040))
    page.screenshot(path=SHOTS / "24-redigerare.png")
    page.get_by_role("button", name="Lägg ut").click()
    expect(dialog).to_be_hidden()
    own.click()
    expect(page.locator("#viewer-image")).to_have_js_property("naturalWidth", 720)
    page.screenshot(path=SHOTS / "25-visning.png")
    page.keyboard.press("Escape")

    # Lågt fönster: allt går att nå
    page.set_viewport_size({"width": 1100, "height": 560})
    page.click(".add-story")
    emoji("🔥")
    page.get_by_role("button", name="Aa Text").click()
    box = dialog.bounding_box()
    publish = page.get_by_role("button", name="Lägg ut").bounding_box()
    check(box["y"] >= 0 and box["y"] + box["height"] <= 560 and publish["y"] + publish["height"] <= 560,
          "rutan och Lägg ut-knappen ryms i ett lågt fönster")
    page.screenshot(path=SHOTS / "26-lagt-fonster.png")
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    check(not errors, f"inga JavaScript-fel {errors}")
    browser.close()
    print("ALLT GICK BRA")
