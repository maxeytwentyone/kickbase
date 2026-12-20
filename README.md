# Kickbase Transfer-Plan

Kleine Web-App zum Planen von Kickbase-Transfers: Top-Ziele mit Plan B, Max-Gebote, Budget, Aufstellung und eine durchsuchbare Liste aller Bundesliga-Spieler mit Marktwert, Trend, Punkteschnitt, Status und eurem Transfermarkt.

Öffnen: https://maxeytwentyone.github.io/kickbase/
iPhone: in Safari öffnen → Teilen → „Zum Home-Bildschirm“.

## Daten

- Dein Plan (Ziele, Gebote, Aufstellung) liegt nur auf deinem Gerät. Backup unter „Budget & Backup“.
- Die Kickbase-Daten holt `scripts/fetch_kickbase.py` per GitHub Action (`.github/workflows/kickbase-daten.yml`) und speichert sie in `data/players.json` und `data/history.json`.
- Kickbase wird nur **einmal täglich gegen 7 Uhr** abgefragt, mit einem Login: Marktwerte aller Spieler (18 Vereinsseiten), euer Transfermarkt und höchstens 25 fehlende Spielerprofile (Einsätze, Punkte). Sind alle Profile erfasst, werden nur noch Spieler nachgeladen, die neu gespielt haben – in der Winterpause also keine.
- Nach jedem abgeschlossenen Spieltag kommen einmalig 18 Kickbase-Vereinsseiten mit den Spieltagspunkten dazu (Form).
- Ohne Kickbase-Konto, im selben Lauf: Spielplan und Tabelle von OpenLigaDB (`data/fixtures.json`), Schlagzeilen aus dem kicker-RSS und von LigaInsider (`data/news.json`) sowie die voraussichtlichen Aufstellungen und Ausfälle von den 18 LigaInsider-Vereinsseiten (pro Spieler nur Startelf/Bank/fehlt + Grund). LigaInsider wird inoffiziell ausgelesen und kann bei Änderungen der Seite ausfallen.
- Die App selbst greift nie auf Kickbase zu. Alles (Liste, Plan, „Team auffüllen“) rechnet mit dem Stand von 7 Uhr.
- Manuell starten (zusätzlicher Zugriff): Actions → „Kickbase-Daten aktualisieren“ → „Run workflow“.

## Einrichtung

Unter Settings → Secrets and variables → Actions → „New repository secret“ anlegen:

| Name | Inhalt |
| --- | --- |
| `KICKBASE_EMAIL` | deine Kickbase-E-Mail |
| `KICKBASE_PASSWORD` | dein Kickbase-Passwort |
| `KICKBASE_LEAGUE` | optional: Name deiner Liga (oder ein Teil davon), falls du in mehreren Ligen bist |

## Weiterentwickeln

- Mit Claude Code: In der Claude-App unter „Code“ dieses Repo auswählen. Die Regeln fürs Projekt stehen in `CLAUDE.md`.
- Tests ohne Netz und ohne Kickbase: `python3 -m pytest tests -q`, Klick-Test der App: `python3 tests/ui_smoke.py` (braucht Playwright).
- `scripts/fetch_kickbase.py` fragt das echte Kickbase nur in GitHub Actions ab und bricht überall sonst vorher ab.

## Hinweis

Kickbase hat keine offizielle Schnittstelle. Das Skript nutzt die inoffizielle API (Community-Doku: https://github.com/kevinskyba/kickbase-api-doc), liest nur und kann jederzeit aufhören zu funktionieren. Die Nutzung erfolgt auf eigenes Risiko.
