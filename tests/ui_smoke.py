"""Klick-Test der App im Browser (iPhone-Größe) mit den echten Daten aus data/. Schlägt fehl, sobald die Seite
einen JavaScript-Fehler wirft. Greift nicht auf Kickbase zu: Die App liest nur data/*.json.

Start:     python3 tests/ui_smoke.py                 (braucht: pip install playwright)
Mit Bildern: python3 tests/ui_smoke.py --shots /tmp/shots   (ein Screenshot pro Ansicht, hell und dunkel)
Browser: nimmt $CHROME_PATH (in Claude-Code-Cloud-Sessions vorhanden), sonst den Chromium von Playwright.
"""
from __future__ import annotations

import functools
import http.server
import os
import pathlib
import sys
import threading

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve():
    handler = functools.partial(Quiet, directory=str(ROOT))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}/"


def run(shots: str | None = None) -> list[str]:
    srv, url = serve()
    errors: list[str] = []
    exe = os.environ.get("CHROME_PATH")
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=exe if exe and os.path.exists(exe) else None,
                                         args=["--disable-background-networking", "--disable-sync", "--no-first-run"])
            for scheme in (("light", "dark") if shots else ("light",)):
                ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                          is_mobile=True, has_touch=True, color_scheme=scheme, locale="de-DE")
                page = ctx.new_page()
                page.on("pageerror", lambda e: errors.append(f"JS-Fehler: {e}"))
                page.on("console", lambda m: errors.append(f"Konsole: {m.text}")
                        if m.type == "error" and "favicon" not in m.text else None)

                def shot(name: str) -> None:
                    if shots:
                        pathlib.Path(shots).mkdir(parents=True, exist_ok=True)
                        page.screenshot(path=f"{shots}/{name}-{scheme}.png", full_page=False)

                page.goto(url + "index.html")
                page.wait_for_function("document.querySelectorAll('#tops .row').length>0", timeout=10000)
                page.wait_for_function("/^\\d+ Spieler/.test(document.querySelector('#plCount').textContent)"
                                       " && document.querySelector('#plCount').textContent!=='0 Spieler'", timeout=15000)
                shot("1-transfers")

                # Top-Ziele: Anzahl begrenzen, Sterne an und aus
                tops = lambda: page.eval_on_selector_all("#tops .star.on", "s => s.map(b => b.dataset.star)")
                assert tops() == ["kimmich", "veerman", "schick"], tops()
                page.click("#topN button[data-v='2']")
                assert tops() == ["kimmich", "veerman"], "Anzahl 2: Schick rutscht zu Preis-Leistung"
                assert page.locator("#vals [data-star=schick]").count() == 1
                assert "Plan B für Schick" in page.inner_text("#vals"), "Plan B von Schick bleibt sichtbar"
                page.click("#vals [data-star=schick]")
                assert "Schon 2 Top-Ziele" in page.inner_text("#topFt"), "Hinweis, wenn alle Plätze belegt sind"
                page.click("#tops [data-star=kimmich]")
                assert tops() == ["veerman"], "Stern weg: Veerman rückt auf Platz 1"
                assert "Ein Platz frei" in page.inner_text("#tops")
                page.click("#vals [data-star=schick]")
                assert tops() == ["veerman", "schick"], tops()
                assert page.inner_text("#potLbl") == "Topf für die Top 2"
                shot("1b-top-ziele")
                page.click("#topN button[data-v='3']")
                page.click("#vals [data-star=kimmich]")
                assert tops() == ["veerman", "schick", "kimmich"], tops()

                # Budget & Backup öffnen und sichern
                page.click("#openSet")
                page.eval_on_selector("#sf", "f => f.requestSubmit()")
                assert not page.eval_on_selector("#sdlg", "d => d.open"), "Budget-Dialog schließt nicht"

                # Spieler: alle Sortierungen, Filter und Horizonte
                page.goto(url + "index.html#spieler")
                for v in page.eval_on_selector_all("#sort option", "os => os.map(o => o.value)"):
                    page.select_option("#sort", v)
                for sel in ("#hzSeg", "#priceF", "#posF", "#sFlt"):
                    for i in range(page.locator(f"{sel} button").count()):
                        page.locator(f"{sel} button").nth(i).click()
                page.locator("#sFlt button").first.click()
                page.locator("#posF button").first.click()
                page.locator("#priceF button").first.click()
                page.select_option("#sort", "gt")
                rows = page.locator("#plList .row").count()
                assert rows > 0, "Spielerliste ist leer"
                shot("2-spieler")
                page.locator("#plList .row").first.click()
                assert page.eval_on_selector("#dlg", "d => d.open"), "Spieler-Dialog öffnet nicht"
                assert page.inner_text("#kbBox").strip(), "Spieler-Dialog ohne Kennzahlen"
                shot("3-spieler-dialog")
                page.keyboard.press("Escape")

                # Aufstellung: alle Formationen, einen Spieler als gekauft aufstellen, Spielerblatt, Plan übernehmen
                page.goto(url + "index.html#aufstellung")
                for f in page.eval_on_selector_all("#luForm option", "os => os.map(o => o.value)"):
                    page.select_option("#luForm", f)
                    assert page.locator("#pitch .sl").count() == 11, "Formation ohne 11 Plätze"
                page.select_option("#luForm", "4-4-2")
                page.locator("#pitch .sl.op").first.click()
                assert page.eval_on_selector("#pdlg", "d => d.open"), "Platz-Auswahl öffnet nicht"
                shot("4a-platz-waehlen")
                page.locator("#plist .pi[data-kb]").first.click()
                page.locator("#psSt button[data-v=own]").click()
                page.fill("#psPaid", "7,5")
                page.click("#psAdd")
                assert page.locator("#pitch .sl.own").count() == 1, "Gekaufter Spieler fehlt auf dem Feld"
                assert page.inner_text("#luRest") == "192,5", "Restbudget nicht 200 − 7,5"
                shot("4b-aufstellung")
                page.locator("#pitch .sl.own").first.click()
                assert page.eval_on_selector("#cdlg", "d => d.open"), "Spielerblatt öffnet nicht"
                assert page.locator("#cTiles div").count() == 4, "Spielerblatt ohne die 4 Kennzahlen"
                shot("4c-spielerblatt")
                page.locator("#cSt button[data-v=plan]").click()
                assert page.inner_text("#luRest") == "200", "Geplant zählt nicht gegen das Budget"
                page.keyboard.press("Escape")
                page.click("#autoBtn")
                shot("4-aufstellung")
                page.click("#optBtn")
                done = "!document.querySelector('#optSum .busy')"
                page.wait_for_function(done, timeout=20000)
                for sel in ("#optPrice", "#optForm", "#optPool"):
                    for i in range(page.locator(f"{sel} button").count()):
                        page.locator(f"{sel} button").nth(i).click()
                        page.wait_for_function(done, timeout=20000)
                page.locator("#optPool button").first.click()
                page.locator("#optPrice button").first.click()
                page.wait_for_function(done, timeout=20000)
                summary = " ".join(page.inner_text("#optSum").split())
                shot("5-team-auffuellen")
                page.keyboard.press("Escape")
                print(f"[{scheme}] {rows} Zeilen in der Spielerliste, Team auffüllen: {summary[:120]}")
                ctx.close()
            browser.close()
    finally:
        srv.shutdown()
    return errors


if __name__ == "__main__":
    out = sys.argv[sys.argv.index("--shots") + 1] if "--shots" in sys.argv else None
    errs = run(out)
    for e in errs:
        print(e)
    if errs:
        sys.exit(f"{len(errs)} Fehler")
    print("ok ui_smoke" + (f" (Bilder in {out})" if out else ""))
