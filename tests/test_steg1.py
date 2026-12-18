"""Startar servern med en tillfällig databas och klickar igenom steg 1 i Edge."""
import json
import os
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from common import PROJECT, SHOTS, temp_folder

PORT = os.environ.get("VIMMEL_TEST_PORT", "8765")
URL = f"http://127.0.0.1:{PORT}"

tmp = temp_folder()
db_file = tmp / "test.db"
log = open(tmp / "server.log", "w", encoding="utf-8")
server = subprocess.Popen(
    [sys.executable, "-m", "uvicorn", "main:app", "--port", PORT],
    cwd=PROJECT, env={**os.environ, "VIMMEL_BOTS": "0", "VIMMEL_DB": str(db_file)}, stdout=log, stderr=log,
)


def status(path, data=None, headers=None):
    req = urllib.request.Request(URL + path, data=data, headers=headers or {})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def check(ok, what):
    print(("OK   " if ok else "FEL  ") + what)
    if not ok:
        raise AssertionError(what)


try:
    for _ in range(100):
        try:
            if status("/") == 200:
                break
        except OSError:
            time.sleep(0.1)
    check(server.poll() is None, "servern kör")
    check(status("/docs") == 200, "/docs finns")
    check(status("/api/me") == 401, "/api/me utan inloggning ger 401")
    body = json.dumps({"name": "X", "username": "csrfuser", "password": "hemligt123"}).encode()
    check(status("/api/register", body, {"Content-Type": "text/plain"}) == 422, "JSON som text/plain avvisas")
    check(status("/api/register", b'{"name":"X"}', {"Content-Type": "application/json"}) == 422, "saknade fält avvisas")

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        context = browser.new_context(viewport={"width": 1280, "height": 800})
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: (errors.append("dialog: " + d.message), d.dismiss()))

        page.goto(URL)
        login, register = page.locator("#login-form"), page.locator("#register-form")
        expect(page.locator("#auth")).to_be_visible()
        expect(page.locator("#app")).to_be_hidden()
        expect(register).to_be_hidden()
        page.screenshot(path=SHOTS / "1-logga-in.png")
        check(True, "utloggad: bara inloggningen syns")

        def fill_register(name, username, password):
            page.click("#tab-register")
            register.locator("[name=name]").fill(name)
            register.locator("[name=username]").fill(username)
            register.locator("[name=password]").fill(password)
            register.locator("button").click()

        fill_register("Test", "ab", "hemligt123")
        expect(register.locator(".error")).to_contain_text("3–20 tecken")
        fill_register("   ", "testare", "hemligt123")
        expect(register.locator(".error")).to_contain_text("Namnet måste")
        page.screenshot(path=SHOTS / "2-skapa-konto-fel.png")
        check(True, "felmeddelanden på svenska vid ogiltiga uppgifter")

        fill_register("Testa Testsson", "TestAre", "hemligt123")
        expect(page.locator("#me-name")).to_have_text("Testa Testsson")
        expect(page.locator("#auth")).to_be_hidden()
        page.screenshot(path=SHOTS / "3-inloggad.png")
        check(True, "registrering loggar in")

        cookie = context.cookies()[0]
        check(cookie["httpOnly"] and cookie["sameSite"] == "Lax", "cookien är HttpOnly och SameSite=Lax")
        page.reload()
        expect(page.locator("#me-name")).to_have_text("Testa Testsson")
        check(True, "fortfarande inloggad efter omladdning")

        page.click("#logout")
        expect(page.locator("#auth")).to_be_visible()
        page.reload()
        expect(page.locator("#auth")).to_be_visible()
        check(status("/api/me", headers={"Cookie": f"{cookie['name']}={cookie['value']}"}) == 401,
              "gamla cookien slutar gälla vid utloggning")

        login.locator("[name=username]").fill("testare")
        login.locator("[name=password]").fill("fel-losenord")
        login.locator("button").click()
        expect(login.locator(".error")).to_have_text("Fel användarnamn eller lösenord")
        login.locator("[name=username]").fill("finnsinte")
        login.locator("button").click()
        expect(login.locator(".error")).to_have_text("Fel användarnamn eller lösenord")
        expect(login.locator("button")).to_be_enabled()
        login.locator("[name=username]").fill("  TESTARE ")
        login.locator("[name=password]").fill("hemligt123")
        login.locator("button").click()
        expect(page.locator("#me-name")).to_have_text("Testa Testsson")
        check(True, "fel lösenord nekas, rätt lösenord loggar in")

        page.click("#logout")
        fill_register("Annan", "testare", "hemligt123")
        expect(register.locator(".error")).to_have_text("Användarnamnet är upptaget")
        check(True, "upptaget användarnamn nekas")

        fill_register("<img src=x onerror=alert(1)>", "elak", "hemligt123")
        expect(page.locator("#me-name")).to_have_text("<img src=x onerror=alert(1)>")
        check(page.locator("#me-name img").count() == 0, "HTML i namn visas som text")

        page.set_viewport_size({"width": 800, "height": 700})
        expect(page.locator(".side")).to_be_hidden()
        page.screenshot(path=SHOTS / "4-smalt-fonster.png")
        check(not errors, f"inga JavaScript-fel {errors}")
        browser.close()

    conn = sqlite3.connect(db_file)
    hashes = [r[0] for r in conn.execute("SELECT password_hash FROM users")]
    conn.close()
    check(len(hashes) == 2 and all(h.startswith("$argon2id$") for h in hashes), "lösenorden är argon2-hashade")
    check(b"hemligt123" not in db_file.read_bytes(), "lösenordet finns inte i klartext i databasen")
    print("ALLT GICK BRA")
except Exception:
    log.flush()
    print((tmp / "server.log").read_text(encoding="utf-8", errors="replace")[-3000:])
    raise
finally:
    server.terminate()
    server.wait(timeout=10)
    log.close()
