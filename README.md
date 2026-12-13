# Kickbase Transfer-Plan

Kleine Web-App zum Planen von Kickbase-Transfers: Top-Ziele mit Plan B, Max-Gebote, Budget, Aufstellung und eine durchsuchbare Liste aller Bundesliga-Spieler mit Marktwert, Trend, Punkteschnitt, Status und eurem Transfermarkt.

Öffnen: https://maxeytwentyone.github.io/kickbase/
iPhone: in Safari öffnen → Teilen → „Zum Home-Bildschirm“.

## Daten

- Dein Plan (Ziele, Gebote, Aufstellung) liegt nur auf deinem Gerät. Backup unter „Budget & Backup“.
- Die Kickbase-Daten holt `scripts/fetch_kickbase.py` per GitHub Action (`.github/workflows/kickbase-daten.yml`) und speichert sie in `data/players.json`:
  - abends ca. 22:35 Uhr: Marktwerte aller Spieler (ca. 20 Abfragen)
  - morgens ca. 7 Uhr: Transfermarkt eurer Liga plus Details der Marktspieler (wenige Abfragen)
  - manuell: Actions → „Kickbase-Daten aktualisieren“ → „Run workflow“

## Einrichtung

Unter Settings → Secrets and variables → Actions → „New repository secret“ anlegen:

| Name | Inhalt |
| --- | --- |
| `KICKBASE_EMAIL` | deine Kickbase-E-Mail |
| `KICKBASE_PASSWORD` | dein Kickbase-Passwort |
| `KICKBASE_LEAGUE` | optional: Name deiner Liga (oder ein Teil davon), falls du in mehreren Ligen bist |

## Hinweis

Kickbase hat keine offizielle Schnittstelle. Das Skript nutzt die inoffizielle API (Community-Doku: https://github.com/kevinskyba/kickbase-api-doc), liest nur und kann jederzeit aufhören zu funktionieren. Die Nutzung erfolgt auf eigenes Risiko.
