# Kickbase Transfer-Plan: Hinweise für Claude

Private Web-App von Max für Kickbase, das Bundesliga-Managerspiel. Er plant damit seinen Kader für den Soft-Reset in der Winterpause. Seine Liga hat 12 Manager, das Budget beträgt 200 Mio. Die Pause dauert vom 21.12.2026 bis Spieltag 15 am 8.–10.1.2027. Die App läuft als Home-Bildschirm-App auf seinem iPhone: https://maxeytwentyone.github.io/kickbase/

Max schreibt Deutsch und nutzt meist die Claude-App auf dem iPhone. Die Kickbase-Regeln kennt er, die musst du nicht erklären. Alle Texte in der App sind auf Deutsch.

## Feste Regeln

1. **Kickbase wird nur einmal täglich abgefragt, und nur aus der GitHub Action.** Max will, dass mit seinem Konto so wenig wie möglich auf Kickbase zugegriffen wird. Zugreifen dürfen nur der tägliche Lauf von `.github/workflows/kickbase-daten.yml` (Cron 5:55 UTC, also etwa 7 Uhr) und Läufe, die Max selbst in GitHub startet.
   - Ruf Kickbase nie aus einer Session auf, also kein curl, WebFetch oder Skript gegen `*.kickbase.com`. `scripts/fetch_kickbase.py` bricht außerhalb von GitHub Actions ab, sobald es gegen das echte Kickbase laufen soll. Diese Sperre (`guard_real_api`) bleibt drin.
   - Starte die Action nicht und starte sie auch nicht neu (`gh workflow run`, `gh run rerun`, `workflow_dispatch` über die API). Füg dem Workflow keine neuen Auslöser hinzu, also kein push, kein pull_request und keine weiteren Crons.
   - Mehr Kickbase-Abfragen pro Lauf nur nach Rückfrage bei Max. Zurzeit sind es etwa 45 pro Lauf: Login, 18 Vereinsseiten, Transfermarkt und bis zu 25 Spielerprofile. Nach jedem abgeschlossenen Spieltag kommen einmal 18 Teamcenter-Seiten dazu. Die Zahl steht am Ende des Logs.
   - `.claude/settings.json` sperrt die passenden Befehle zusätzlich. Nimm keine Kickbase-Domain in die Netzwerkfreigaben der Cloud-Umgebung auf.
2. **Das Repo ist öffentlich, die Action-Logs auch.** Zugangsdaten, Liga- und Managernamen sowie E-Mail-Adressen gehören weder in Code noch in Daten, Logs (print) oder Commit-Messages. Die Secrets `KICKBASE_EMAIL`, `KICKBASE_PASSWORD` und `KICKBASE_LEAGUE` liegen nur in GitHub und sind in Sessions nicht verfügbar. Max legt sie selbst an unter Settings → Secrets and variables → Actions.
3. **Die App greift nie auf Kickbase zu.** Sie liest nur `data/*.json` und rechnet überall mit dem Stand des täglichen Laufs.
4. **`data/` schreibt nur die Action.** Ändere die Dateien nicht von Hand und committe sie nicht, sonst gibt es Konflikte mit den täglichen Daten-Commits.
5. **Max' Plan liegt nur auf seinem iPhone**, im localStorage unter `kickbase-plan-v1`, mit Backup per Export. Wenn du das Format änderst, müssen alte Pläne und Backups weiter laden.
6. **Behaupte über Spieler nichts aus dem Gedächtnis**, etwa zu Sperren, Verletzungen, Rollen oder Wechseln. Prüf vorher Status, `ls`/`lr` und `data/news.json`, bei Bedarf auch das Web. Beispiel: Kimmich war im Dezember gesperrt, ist nach der Pause aber wieder spielberechtigt.

## Aufbau

| Datei | Inhalt |
| --- | --- |
| `index.html` | Die ganze App: HTML, CSS und JS in einer Datei, ohne Build und ohne Abhängigkeiten |
| `sw.js` | Service Worker (network-first). Bei Änderungen an der App `CACHE` hochzählen, zurzeit `kickbase-v5` |
| `manifest.webmanifest`, `icon-*.png`, `.nojekyll` | Home-Bildschirm-App und GitHub Pages |
| `scripts/fetch_kickbase.py` | Täglicher Abruf, nur mit der Standardbibliothek. Die Kickbase-API ist inoffiziell, Community-Doku: https://github.com/kevinskyba/kickbase-api-doc |
| `scripts/sources.py` | Quellen ohne Kickbase-Konto: OpenLigaDB (Spielplan, Tabelle), kicker-RSS und die LigaInsider-Vereinsseiten (voraussichtliche Aufstellung, Ausfälle, News, 2 s Pause pro Seite) |
| `data/` | `players.json`, `history.json` (Marktwerte, 21 Tage), `fixtures.json`, `form.json` (Punkte der letzten 6 Spieltage), `news.json` (10 Tage) |
| `tests/` | Tests ohne Netz, siehe unten |

### data/players.json

`{v, updated, market_updated, teams: {Vereins-ID: Name}, players: [...], market: [...], fmd: [Spieltage der Form]}`

- **Spieler:** `id`, `n` (voller Name), `ln` (Nachname), `t` (Vereins-ID), `pos` (1 TW, 2 ABW, 3 MF, 4 ST), `st` (Status), `mv` (Marktwert), `d` (Änderung seit gestern), `mvt` (Trend 0/1/2), `ap` (Punkteschnitt), `tp` (Gesamtpunkte), `g` (Einsätze), `sx` (Statustext), `dts` (Profil vom), `apd` (Schnitt beim Laden des Profils), `w`/`wd` (Marktwert-Änderung über `wd` Tage, höchstens 7), `ls` (LigaInsider: 1 Startelf, 0 Kader, −1 fehlt, null keine Aussage), `lr` (Grund), `lu` (LigaInsider-Pfad), `f` (Punkte der letzten Spieltage).
- **Markt:** `id`, `prc` (Preis), `exp` (Ablauf), `kb` (true = von Kickbase gelistet). Managernamen werden nicht gespeichert.
- **Status:** 0 fit, 1 verletzt, 2 angeschlagen, 4 Aufbautraining, 8 Rot, 16 Gelb-Rot, 32 Gelb-Sperre, 128 nicht mehr in der Liga, 256 abwesend.

### App (index.html)

- **Tabs:** Transfers (`#plan`), Spieler (`#spieler`), Aufstellung (`#aufstellung`). Dialoge: `dlg` (Spieler), `sdlg` (Budget & Backup), `pdlg` (Platz wählen), `odlg` (Team auffüllen).
- **Startplan (`SEED`):** Top-Ziele 1–3 mit je einer Alternative. **Standardwerte (`DEF`):** Budget 200 Mio, 125 Mio für die Top 3, Konkurrenz-Aufschlag `ov` 25 Mio für Favoriten und `ovb` 5 % für unbekannte Spieler. In Max' Liga zahlen die Konkurrenten für Favoriten oft 15–30 Mio über Marktwert und kennen alle News. Er sucht deshalb massiv unterbewertete Spieler.
- **Bewertung (`calcMB`, `signals`):** Die erwarteten Punkte ergeben sich aus dem geschrumpften Schnitt, der Form, der Startelf-Chance (LigaInsider, Status) und dem Programm. Das Programm ist die Gegnerstärke aus OpenLigaDB für 1, 3 oder 5 Partien ab `PLAN_FROM` = 2026-12-21. Daraus berechnet die App Moneyball-Score, Beliebtheit, realistischen Preis (`overpay`, `expPrice`) und den Geheimtipp-Score, nach dem standardmäßig sortiert wird. Dazu kommen Signale wie „Neue Rolle“.
- **Team auffüllen (`solveOpt`):** Rucksack-DP je Position, kombiniert über alle Formationen. Rechnet standardmäßig mit realistischen Preisen.
- **Formationen:** 4-4-2, 4-2-4, 3-4-3, 4-3-3, 5-3-2, 3-5-2, 5-4-1, 4-5-1, 3-6-1, 5-2-3.
- **Design:** wie eine iOS-App (folgt Hell/Dunkel, Akzent iOS-Blau, Spielfeld neutral grau, großer Titel, Karten), gebaut fürs iPhone.

## Testen

- `python3 -m pytest tests -q` (oder `python3 tests/test_abruf.py`): spielt den kompletten Abruf gegen einen Fake-Kickbase-Server und nachgebaute Seiten durch, ohne Netz. Prüft auch die Sperre.
- `python3 tests/ui_smoke.py` (vorher `pip install playwright`, nutzt `$CHROME_PATH`): klickt die App in iPhone-Größe mit den echten `data/*.json` durch und schlägt bei JS-Fehlern fehl. Mit `--shots /tmp/shots` legt er Screenshots (hell und dunkel) zum Anschauen ab.
- Nach Änderungen an `index.html` immer den UI-Test laufen lassen, nach Änderungen an `scripts/` die Abruf-Tests.
- Die echten Seiten (LigaInsider, OpenLigaDB, kicker) sind in Cloud-Sessions normalerweise nicht erreichbar. Was die Parser wirklich liefern, zeigt das Log des täglichen Laufs: `gh api 'repos/maxeytwentyone/kickbase/actions/runs?event=schedule&per_page=1' --jq '.workflow_runs[0].id'`, dann `gh api repos/maxeytwentyone/kickbase/actions/runs/<run>/jobs --jq '.jobs[0].id'` und `gh api repos/maxeytwentyone/kickbase/actions/jobs/<job>/logs`. Lässt die Session den Download nicht zu, kann Max das Log in GitHub öffnen und dir die Zeilen schicken.

## Änderungen veröffentlichen

- GitHub Pages veröffentlicht `main`. Eine Änderung ist erst dort in der App, die sie beim nächsten Öffnen nachlädt.
- Die Action committet täglich `data/` auf `main`, deshalb vor jedem Push `git pull --rebase origin main`.
- Bisher gehen fertige und getestete Änderungen direkt auf `main`, damit Max sie gleich auf dem iPhone hat. Will er vorher prüfen, sagt er es. Dann nur Branch bzw. Pull Request.
- Commit-Messages schreibst du kurz und auf Deutsch.

## Stand und offene Punkte (20.12.2026)

- `KICKBASE_LEAGUE` ist noch nicht gesetzt. Das Skript nimmt deshalb die erste von 2 Ligen, und der Transfermarkt bleibt leer. Das Secret muss Max selbst anlegen, der Wert ist ein Teil des Liganamens.
- GitHub hat den geplanten Lauf zuletzt erst zwischen 12 und 13 Uhr deutscher Zeit gestartet statt um 7 Uhr, weil sich geplante Workflows verzögern. Kickbase wird trotzdem nur einmal täglich abgefragt.
- Seit dem 14. Spieltag erkennt der Parser immer weniger LigaInsider-Aufstellungen: am 18.12. noch 18 von 18, am 19.12. 16, am 20.12. nur 6. Vermutlich zeigt LigaInsider nach dem letzten Spiel vor der Pause keine Aufstellung mehr, bis die für Januar erscheint. Für die übrigen Vereine steht `ls` auf null, und das Signal „Neue Rolle“ fehlt. Idee: die letzte erkannte Aufstellung mit Datum behalten. Den Stand mit 18 von 18 hat `data/players.json` in der Git-Historie, zum Beispiel vom 18.12.
- Spielerprofile: 25 pro Lauf, am 20.12. waren 175 von 296 Kandidaten erfasst.
- Form gibt es bisher nur für Spieltag 13. Spieltag 14 kommt mit dem ersten Lauf nach dem 20.12.
- Die Action warnt, dass `actions/checkout@v4` und `actions/setup-python@v5` noch auf dem veralteten Node 20 laufen.
