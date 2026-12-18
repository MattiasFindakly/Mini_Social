"""Ljust och mörkt läge: följer datorn, går att byta, sparas och går att läsa."""
from playwright.sync_api import expect, sync_playwright

from common import SHOTS, URL, check, vimmel

# Kontrasten mellan texten och det som ligger bakom, för allt som syns
CONTRAST = """() => {
  const light = (c) => {
    const [r, g, b] = c.map((v) => ((v /= 255) <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const parse = (text) => (text.match(/[\\d.]+/g) || []).map(Number);
  const behind = (e) => {
    for (; e; e = e.parentElement) {
      if (getComputedStyle(e).backgroundImage !== 'none') return null; // färgtoning, hoppa över
      const c = parse(getComputedStyle(e).backgroundColor);
      if (c.length === 3 || c[3] === 1) return c.slice(0, 3);
    }
    return [255, 255, 255];
  };
  const bad = [];
  for (const e of document.querySelectorAll('body *')) {
    const own = [...e.childNodes].some((n) => n.nodeType === 3 && /[a-zåäö]/i.test(n.data));
    const box = e.getBoundingClientRect();
    if (!(own || e.matches('input, textarea, select')) || !box.width || !e.checkVisibility()) continue;
    const back = behind(e);
    if (!back) continue;
    const [a, b] = [light(parse(getComputedStyle(e).color).slice(0, 3)), light(back)].sort((x, y) => y - x);
    const ratio = (a + 0.05) / (b + 0.05);
    const large = parseFloat(getComputedStyle(e).fontSize) >= 18.6 || e.matches('.button, .logo');
    if (ratio < (large ? 3 : 4.5)) bad.push(`${e.tagName}.${e.className} "${e.textContent.trim().slice(0, 20)}" ${ratio.toFixed(1)}`);
  }
  return [...new Set(bad)];
}"""

with vimmel() as (db_file, uploads), sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    errors = []

    def new_page(scheme, context=None):
        context = context or browser.new_context(viewport={"width": 1280, "height": 900}, color_scheme=scheme)
        page = context.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(URL)
        return page

    theme = lambda page: page.evaluate("document.documentElement.dataset.theme")
    check(theme(new_page("light")) == "light" and theme(new_page("dark")) == "dark", "första gången följs datorn")

    page = new_page("dark")
    check(page.evaluate(CONTRAST) == [], f"inloggningen går att läsa i mörkt {page.evaluate(CONTRAST)}")
    page.click("#tab-register")
    form = page.locator("#register-form")
    form.locator("[name=name]").fill("Bo Berg")
    form.locator("[name=username]").fill("bobo")
    form.locator("[name=password]").fill("hemligt123")
    form.locator("button").click()
    expect(page.locator("#app")).to_be_visible()
    page.emulate_media(color_scheme="light")
    expect(page.locator("html")).to_have_attribute("data-theme", "light")
    page.emulate_media(color_scheme="dark")
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    check(True, "byter datorn medan sidan är öppen följer den med")

    page.fill("#post-form textarea", "Ett inlägg i mörkret")
    page.locator("#post-form").get_by_role("button", name="Publicera").click()
    post = page.locator("#posts .post").first
    post.locator(".comment-toggle").click()
    post.locator(".comment-form input[name=text]").fill("Och en kommentar")
    post.locator(".comment-form").get_by_role("button", name="Skicka").click()
    expect(post.locator(".comment-text")).to_have_text("Och en kommentar")
    post.locator(".reaction").first.click()
    expect(post.locator(".reaction.mine")).to_have_count(1)
    for scheme in ("dark", "light"):
        page.emulate_media(color_scheme=scheme)
        expect(page.locator("html")).to_have_attribute("data-theme", scheme)
        page.mouse.move(640, 5)
        page.wait_for_timeout(300)
        bad = page.evaluate(CONTRAST)
        check(bad == [], f"startsidan går att läsa i {scheme} {bad}")
        page.screenshot(path=SHOTS / f"50-hem-{scheme}.png")
    page.emulate_media(color_scheme="dark")
    page.goto(URL + "/#/u/bobo")
    expect(page.locator("#profile-name")).to_have_text("Bo Berg")
    page.click("#edit-profile")
    page.wait_for_timeout(200)
    bad = page.evaluate(CONTRAST)
    check(bad == [], f"profilen och dess ruta också {bad}")
    page.screenshot(path=SHOTS / "51-profil-dark.png")
    page.locator("#profile-dialog .close").click()

    page.click("#theme")
    check(theme(page) == "light", "knappen byter")
    page.reload()
    expect(page.locator("#app")).to_be_visible()
    check(theme(page) == "light", "valet sparas, även om datorn är mörk")
    page.emulate_media(color_scheme="light")
    page.emulate_media(color_scheme="dark")
    page.wait_for_timeout(200)
    check(theme(page) == "light", "och ändras inte när datorn byter")
    check(not errors, f"inga JavaScript-fel {errors}")
    browser.close()
    print("ALLT GICK BRA")
