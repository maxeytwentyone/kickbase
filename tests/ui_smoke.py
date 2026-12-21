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
                page.wait_for_function("document.querySelectorAll('#wish .row').length>0", timeout=10000)
                page.wait_for_function("/^\\d+ Spieler/.test(document.querySelector('#plCount').textContent)"
                                       " && document.querySelector('#plCount').textContent!=='0 Spieler'", timeout=15000)
                assert page.is_visible("#today") and "Spieltag" in page.inner_text("#today"), "Heute-Karte fehlt"
                shot("1-transfers")

                # Wunschspieler: Stern an und aus. Wer im Kader ist, steht nicht unter „Beobachtet“.
                wish = lambda: sorted(page.eval_on_selector_all("#mktL .star.on, #wish .star.on", "s => s.map(b => b.dataset.star)"))
                assert wish() == ["kimmich", "schick", "veerman"], wish()
                assert page.inner_text("#sqTxt") == "3 von 15", page.inner_text("#sqTxt")
                assert "Ersatz für Kimmich" in page.inner_text("#vals")
                page.click("#vPlan [data-star=kimmich]")
                assert wish() == ["schick", "veerman"], wish()
                assert page.locator("#vPlan [data-star=kimmich]").count() == 0, "Kimmich (Kader) gehört nicht zu Beobachtet"
                page.click("#vals [data-star=pavlovic]")
                assert wish() == ["pavlovic", "schick", "veerman"], wish()
                shot("1b-wunschspieler")
                page.click("#vPlan [data-star=pavlovic]")
                assert page.locator("#vals [data-star=pavlovic]").count() == 1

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
                assert page.eval_on_selector("#cdlg", "d => d.open"), "Spielerblatt öffnet nicht"
                assert page.locator("#cTiles div").count() == 4
                info = page.inner_text("#cInfo")
                assert "Marktwert" in info and "Nächste Gegner" in info, info
                shot("3a-spielerblatt")
                page.click("#cMore")
                assert page.eval_on_selector("#dlg", "d => d.open"), "Spieler-Dialog öffnet nicht"
                assert page.inner_text("#kbBox").strip(), "Spieler-Dialog ohne Kennzahlen"
                shot("3-spieler-dialog")
                name = page.input_value("#fName")
                if not page.is_checked("#fWish"):
                    page.check("#fWish")
                    page.click("#saveBtn")
                    assert not page.eval_on_selector("#dlg", "d => d.open"), "Spieler-Dialog schließt nicht"
                    page.goto(url + "index.html#plan")
                    assert name in page.inner_text("#wish"), "Neuer Wunschspieler fehlt in der Liste"
                else:
                    page.keyboard.press("Escape")

                # Aufstellung: alle Formationen, Kader unter dem Feld, gekauft und geplant, Ersatz, Bank, höchstens 15
                page.goto(url + "index.html#aufstellung")
                for f in page.eval_on_selector_all("#luForm option", "os => os.map(o => o.value)"):
                    page.select_option("#luForm", f)
                    assert page.locator("#pitch .sl").count() == 11, "Formation ohne 11 Plätze"
                page.select_option("#luForm", "4-4-2")
                kader = lambda: page.locator("#kader .pi").count()
                assert kader() == 3 and "3 von 15" in page.inner_text("#kCnt"), page.inner_text("#kCnt")
                page.locator("#pitch .sl.op").first.click()
                assert page.eval_on_selector("#pdlg", "d => d.open"), "Platz-Auswahl öffnet nicht"
                shot("4a-platz-waehlen")
                # Bis 1 Mio: alle billigen Spieler der Position, nach Einsatzchance sortiert
                page.click("#pSort button[data-v=cheap]")
                cheap = page.locator("#plist .pi[data-kb]")
                assert cheap.count() >= 10, f"nur {cheap.count()} billige Spieler"
                prices = [float(x.split()[0].replace(",", ".")) for x in cheap.locator(".pz").all_inner_texts()]
                assert max(prices) <= 1, prices
                ch = [int(x) for x in cheap.locator(".rk").all_inner_texts()]
                assert ch == sorted(ch, reverse=True), ch
                assert "Einsatz ~" in cheap.first.inner_text()
                shot("4a2-bis-1-mio")
                page.click("#pSort button[data-v=mb]")
                page.locator("#plist .pi[data-kb]").first.click()
                page.locator("#psSt button[data-v=own]").click()
                page.fill("#psPaid", "7,5")
                page.click("#psAdd")
                assert page.locator("#pitch .sl.own").count() == 1, "Gekaufter Spieler fehlt auf dem Feld"
                assert page.inner_text("#luRest") == "192,5", "Restbudget nicht 200 − 7,5"
                assert kader() == 4, "Gekaufter Spieler fehlt in der Kaderliste"
                shot("4b-aufstellung")
                assert "Check vor dem Spieltag" in page.inner_text("#mdChk")
                page.locator("#pitch .sl.own").first.click()
                assert page.eval_on_selector("#cdlg", "d => d.open"), "Spielerblatt öffnet nicht"
                assert page.locator("#cTiles div").count() == 4, "Spielerblatt ohne die 4 Kennzahlen"
                page.locator("#cSt button[data-v=plan]").click()
                assert page.inner_text("#luRest") == "200", "Geplant zählt nicht gegen das Budget"
                page.locator("#cSt button[data-v=own]").click()
                assert page.inner_text("#luRest") == "192,5"

                # Verkauf: Erlös 9 statt Kaufpreis 7,5 ergibt 201,5, der Eintrag steht im Budget-Dialog
                page.click("#cAct [data-act=sell]")
                page.fill("#cSold", "9")
                assert "+1,5 Mio" in page.inner_text("#cSoldTxt"), page.inner_text("#cSoldTxt")
                page.click("#cAct [data-act=sold]")
                assert page.inner_text("#luRest") == "201,5", page.inner_text("#luRest")
                assert kader() == 3, "Verkaufter Spieler steht noch im Kader"
                page.keyboard.press("Escape")
                page.goto(url + "index.html#plan")
                assert page.inner_text("#rest") == "201,5"
                page.click("#openSet")
                assert page.locator("#slList .orow").count() == 1, "Verkauf fehlt im Budget-Dialog"
                page.click("#slList [data-sx]")
                assert page.locator("#slList .orow").count() == 0 and page.inner_text("#rest") == "200"
                page.keyboard.press("Escape")
                page.goto(url + "index.html#aufstellung")

                # Verloren: der Ersatz rückt auf denselben Platz
                page.click("#pitch .sl[data-id=kimmich]")
                assert "Pavlović" in page.inner_text("#cAct"), "Ersatz fehlt im Spielerblatt"
                page.click("#cAct [data-act=wish]")
                assert "Stern weg" in page.inner_text("#cAct")
                shot("4c-spielerblatt")
                page.click("#cAct [data-act=lost]")
                assert page.locator("#pitch .sl[data-id=pavlovic]").count() == 1, "Ersatz rückt nicht nach"
                assert page.locator("#pitch .sl[data-id=kimmich]").count() == 0
                assert "Kimmich" not in page.inner_text("#kader") and kader() == 3

                # Ersatz entfernen und neu wählen, auf die Bank und wieder aufstellen
                page.click("#pitch .sl[data-id=veerman]")
                page.click("#cAct [data-act=alt]")
                assert page.inner_text("#pt") == "Ersatz für Veerman", page.inner_text("#pt")
                page.click("#plist [data-none]")
                assert "Ersatz festlegen" in page.inner_text("#cAct")
                page.click("#cAct [data-act=alt]")
                page.locator("#plist .pi[data-kb]").first.click()
                assert "Ersatz:" in page.inner_text("#cAct")
                page.click("#cAct [data-act=bench]")
                assert page.locator("#pitch .sl[data-id=veerman]").count() == 0 and "Bank" in page.inner_text("#cMeta")
                page.click("#cAct [data-act=in]")
                assert page.locator("#pitch .sl[data-id=veerman]").count() == 1, "Aufstellen von der Bank klappt nicht"
                page.keyboard.press("Escape")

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
                if page.is_enabled("#optApply"):
                    page.click("#optApply")
                    assert page.locator("#pitch .sl.op").count() == 0, "Team auffüllen lässt Plätze frei"
                    assert kader() <= 15, "Team auffüllen sprengt den Kader"
                    # Rückgängig-Leiste und Bearbeiten: einzeln entfernen, dann zurückholen
                    assert page.is_visible("#undoBar") and "übernommen" in page.inner_text("#undoTxt")
                    n1 = kader()
                    page.click("#kEdit")
                    assert page.locator("#kader [data-rm]").count() > 0 and page.is_visible("#kBulk")
                    shot("4e-bearbeiten")
                    page.locator("#kader [data-rm]").first.click()
                    assert kader() == n1 - 1 and "entfernt" in page.inner_text("#undoTxt")
                    page.click("#undoBtn")
                    assert kader() == n1 and not page.is_visible("#undoBar")
                    page.click("#kEdit")
                else:
                    page.keyboard.press("Escape")

                # Über „Hinzufügen“ auf die Bank, bis der Kader voll ist (15)
                while kader() < 15:
                    page.click("#kAdd")
                    page.locator("#plist .pi[data-kb]").first.click()
                    page.click("#psAdd")
                assert "15 von 15" in page.inner_text("#kCnt"), page.inner_text("#kCnt")
                page.click("#kAdd")
                assert page.is_visible("#pMsg") and "voll" in page.inner_text("#pMsg"), "Kein Hinweis bei vollem Kader"
                page.locator("#plist .pi[data-kb]").first.click()
                assert page.is_visible("#pList") and kader() == 15, "Ein 16. Spieler ließ sich hinzufügen"
                page.keyboard.press("Escape")
                if page.is_visible("#autoBtn"):
                    free = page.locator("#pitch .sl.op").count()
                    page.click("#autoBtn")
                    assert page.locator("#pitch .sl.op").count() < free, "Bank füllt keine freien Plätze"
                shot("4-aufstellung")
                page.locator("#kader .kh").first.scroll_into_view_if_needed()
                shot("4d-kader")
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
