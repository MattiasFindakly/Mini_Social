"""Bilden i en händelse: dra i sidor och hörn, och som hel bakgrund i rätt proportioner."""
import base64

from playwright.sync_api import expect, sync_playwright

from common import SHOTS, URL, check, vimmel
from bilder import file, png

GREEN, SUN = (0, 255, 0), (255, 214, 90)

BOX = """([c, tol, wanted]) => {
  const canvas = document.querySelector('#story-canvas');
  const d = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height).data;
  let x1 = 1e9, y1 = 1e9, x2 = -1, y2 = -1;
  for (let i = 0; i < d.length; i += 4) {
    const hit = Math.abs(d[i] - c[0]) <= tol && Math.abs(d[i+1] - c[1]) <= tol && Math.abs(d[i+2] - c[2]) <= tol;
    if (hit === wanted) {
      const x = (i / 4) % canvas.width, y = Math.floor(i / 4 / canvas.width);
      x1 = Math.min(x1, x); y1 = Math.min(y1, y); x2 = Math.max(x2, x); y2 = Math.max(y2, y);
    }
  }
  return [x1, y1, x2 + 1, y2 + 1];
}"""

with vimmel() as (db_file, uploads), sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_context(viewport={"width": 1280, "height": 900}).new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(URL)
    page.click("#tab-register")
    form = page.locator("#register-form")
    form.locator("[name=name]").fill("Rita Rit")
    form.locator("[name=username]").fill("rita")
    form.locator("[name=password]").fill("hemligt123")
    form.locator("button").click()
    expect(page.locator("#app")).to_be_visible()
    page.click(".add-story")
    canvas, fill = page.locator("#story-canvas"), page.locator("#story-fill")
    page.get_by_label("Egen bakgrundsfärg").fill("#00ff00")

    def screen(point):
        r = canvas.bounding_box()
        return r["x"] + point[0] * r["width"] / 720, r["y"] + point[1] * r["height"] / 1280

    def drag(start, end):
        page.mouse.move(*screen(start))
        page.mouse.down()
        page.mouse.move(*screen(end), steps=8)
        page.mouse.up()

    def pixel(x, y):
        return tuple(canvas.evaluate(
            "(c, p) => Array.from(c.getContext('2d').getImageData(p[0], p[1], 1, 1).data).slice(0, 3)", [x, y]))

    def near(a, b, tol=4):
        return all(abs(i - j) <= tol for i, j in zip(a, b))

    def cursor(point):
        page.mouse.move(*screen(point))
        return canvas.evaluate("c => c.style.cursor")

    def measure():
        """Bildens ruta (vänster, topp, höger, botten): avmarkera, mät allt som inte är grönt, markera igen."""
        outside = [c for c in [(120, 60), (600, 60), (120, 1220), (600, 1220)] if near(pixel(*c), GREEN, 40)]
        page.mouse.click(*screen(outside[0]))
        box = page.evaluate(BOX, [list(GREEN), 60, False])
        page.mouse.click(*screen(((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)))
        expect(fill).to_be_visible()
        return box

    def about(box, left, top, right, bottom, tol=8):
        ok = all(abs(a - b) <= tol for a, b in zip(box, (left, top, right, bottom)))
        if not ok:
            print("     rutan är", box, "väntat", (left, top, right, bottom))
        return ok

    page.locator("#story-file").set_input_files(file("b.png", png(600, 500)))
    expect(fill).to_be_visible()
    check(about(measure(), 0, 340, 720, 940), "bilden hamnar mitt på i sina proportioner")
    check([cursor(c) for c in [(698, 640), (22, 640), (360, 940), (360, 340)]]
          == ["ew-resize", "ew-resize", "ns-resize", "ns-resize"], "pilar vid sidorna")
    check([cursor(c) for c in [(698, 940), (22, 340), (698, 340), (22, 940)]]
          == ["nwse-resize", "nwse-resize", "nesw-resize", "nesw-resize"], "och sneda pilar i alla fyra hörn")

    drag((698, 640), (498, 640))
    check(about(measure(), 0, 340, 520, 940), "höger sida: bara bredden ändras, vänstra sidan ligger still")
    drag((22, 640), (122, 640))
    check(about(measure(), 100, 340, 520, 940), "vänster sida: högra sidan ligger still")
    drag((310, 940), (310, 1140))
    check(about(measure(), 100, 340, 520, 1140), "undersidan: bara höjden ändras")
    drag((310, 340), (310, 240))
    check(about(measure(), 100, 240, 520, 1140), "översidan: undersidan ligger still")

    drag((520, 1140), (415, 915))
    check(about(measure(), 205, 465, 415, 915), "nedre högra hörnet krymper allt lika mycket")
    drag((205, 465), (100, 240))
    check(about(measure(), 100, 240, 520, 1140), "övre vänstra hörnet gör det större igen")
    drag((520, 690), (10, 690))
    narrow = measure()
    check(about(narrow, 100, 240, 180, 1140), "den kan inte dras smalare än så här")
    check(cursor((140, 690)) == "move", "och går fortfarande att flytta")
    page.screenshot(path=SHOTS / "36-handtag.png")

    # Hela bakgrunden: riktiga proportioner igen, suddig förstoring bakom
    fill.check()
    sharp = page.evaluate(BOX, [list(SUN), 6, True])
    check(about(sharp, 240, 580, 480, 820, 6), f"solen är rund igen, alltså rätt proportioner {sharp}")
    check(all(not near(pixel(*c), GREEN, 40) for c in [(5, 5), (715, 5), (5, 1275), (715, 1275)]),
          "hela bakgrunden täcks")
    edge = lambda y: pixel(100, y)
    check(sum(abs(a - b) for a, b in zip(edge(330), edge(350))) > 25, "bilden har en tydlig kant mot det suddiga")
    check(sum(abs(a - b) for a, b in zip(edge(100), edge(130))) < 25, "bakom är det mjukt")
    drag((698, 640), (598, 640))
    check(near(pixel(300, 640), SUN, 8) and not near(pixel(5, 5), GREEN, 40), "man kan fortfarande dra i sidorna")
    fill.uncheck()
    check(about(measure(), 0, 340, 720, 940), "avbockad: hela bilden mitt på, utan suddig bakgrund")

    # En liggande bild som liknar ett foto
    landscape = page.evaluate("""() => {
      const c = document.createElement('canvas'); c.width = 1600; c.height = 900;
      const x = c.getContext('2d');
      const sky = x.createLinearGradient(0, 0, 0, 900); sky.addColorStop(0, '#2b6cb0'); sky.addColorStop(1, '#fbd38d');
      x.fillStyle = sky; x.fillRect(0, 0, 1600, 900);
      x.fillStyle = '#fff5b1'; x.beginPath(); x.arc(1200, 260, 110, 0, 7); x.fill();
      x.fillStyle = '#2f855a'; x.beginPath(); x.moveTo(0, 900); x.lineTo(0, 650); x.lineTo(450, 380);
      x.lineTo(900, 700); x.lineTo(1150, 560); x.lineTo(1600, 800); x.lineTo(1600, 900); x.fill();
      x.fillStyle = '#c53030'; x.fillRect(60, 720, 180, 120); x.fillRect(1360, 720, 180, 120);
      return c.toDataURL('image/png').split(',')[1];
    }""")
    page.locator("#story-file").set_input_files(file("l.png", base64.b64decode(landscape)))
    fill.check()
    red = page.evaluate(BOX, [[197, 48, 48], 10, True])
    check(red[0] < 40 and red[2] > 680, "hela bredden av en liggande bild syns")
    page.screenshot(path=SHOTS / "37-suddig.png")
    page.get_by_role("button", name="Lägg ut").click()
    expect(page.locator("#story-dialog")).to_be_hidden()
    url = page.request.get(URL + "/api/stories").json()[0]["stories"][0]["image"]
    corner = page.evaluate("""async (url) => {
      const img = new Image(); img.src = url; await img.decode();
      const c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
      const x = c.getContext('2d'); x.drawImage(img, 0, 0);
      return Array.from(x.getImageData(5, 5, 1, 1).data).slice(0, 3);
    }""", url)
    check(not near(tuple(corner), GREEN, 40), "den suddiga bakgrunden är med när man lägger ut")
    check(not errors, f"inga JavaScript-fel {errors}")
    browser.close()
    print("ALLT GICK BRA")
