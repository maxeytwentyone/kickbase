# Kickbase Transfer-Plan

Kleine Web-App zum Planen von Kickbase-Transfers: Kader mit bis zu 15 gekauften und geplanten Spielern, Wunschspieler mit Ersatz, Max-Gebote, Budget, Aufstellung und eine durchsuchbare Liste aller Bundesliga-Spieler mit Marktwert, Trend, Punkteschnitt, Status und eurem Transfermarkt.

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
- Den Tageslauf um 7 Uhr startet ein Wecker (siehe unten). GitHubs eigener Zeitplan bleibt als Ersatz, startet aber oft Stunden zu spät. Wer zuerst kommt, holt die Daten. Der zweite Lauf merkt, dass heute schon abgefragt wurde, und endet vor dem Login.
- Voraussichtliche Aufstellungen: Nach dem Spiel eines Vereins zeigt LigaInsider bis zur nächsten Prognose keine an. Dann gilt die zuletzt erkannte weiter, und die App zeigt im Spielerdialog, von wann sie ist.

## Einrichtung

Unter Settings → Secrets and variables → Actions → „New repository secret“ anlegen:

| Name | Inhalt |
| --- | --- |
| `KICKBASE_EMAIL` | deine Kickbase-E-Mail |
| `KICKBASE_PASSWORD` | dein Kickbase-Passwort |
| `KICKBASE_LEAGUE` | optional: Name deiner Liga (oder ein Teil davon), falls du in mehreren Ligen bist |

### Pünktlich um 7 Uhr: Wecker einrichten

GitHub startet geplante Läufe zurzeit oft 5–10 Stunden zu spät. Pünktlich wird es, wenn ein externer Wecker den Lauf um 6:55 Uhr über die GitHub-API startet.

1. **Token anlegen:** GitHub → Profilbild → Settings → Developer settings → Personal access tokens → Fine-grained tokens → „Generate new token“.
   - Repository access: „Only select repositories“ → `kickbase`
   - Permissions → Repository permissions → **Actions: Read and write** (sonst nichts)
   - Ablaufdatum setzen, zum Beispiel 1 Jahr
2. **Wecker anlegen**, zum Beispiel bei cron-job.org (kostenlos) → „Create cronjob“:
   - URL: `https://api.github.com/repos/maxeytwentyone/kickbase/actions/workflows/kickbase-daten.yml/dispatches`
   - Zeitplan: täglich um 6:55 Uhr, Zeitzone Europe/Berlin
   - Erweitert: Methode `POST`, Header `Authorization: Bearer <Token>`, `Accept: application/vnd.github+json`, `X-GitHub-Api-Version: 2022-11-28`, `Content-Type: application/json`
   - Body: `{"ref":"main","inputs":{"mode":"daily"}}`
   - Antwortet GitHub mit 204 (oder 200), ist der Lauf gestartet. Er erscheint unter Actions als „workflow_dispatch“.

   Ohne fremden Dienst geht es auch mit dem iPhone: Kurzbefehle → Automation → Tageszeit 6:55 → „Sofort ausführen“ → Aktion „Inhalte von URL abrufen“ mit derselben URL, Methode POST, denselben Headern und dem Body als JSON. Das klappt nur, wenn das iPhone dann online ist.
3. **Vorsicht mit dem Token:** Wer ihn hat, kann den Lauf beliebig oft starten und damit Kickbase öfter abfragen. Leg ihn nur beim Wecker ab. Wird er bekannt, lösch ihn auf GitHub.

## Weiterentwickeln

- Mit Claude Code: In der Claude-App unter „Code“ dieses Repo auswählen. Die Regeln fürs Projekt stehen in `CLAUDE.md`.
- Tests ohne Netz und ohne Kickbase: `python3 -m pytest tests -q`, Klick-Test der App: `python3 tests/ui_smoke.py` (braucht Playwright).
- `scripts/fetch_kickbase.py` fragt das echte Kickbase nur in GitHub Actions ab und bricht überall sonst vorher ab.

## Hinweis

Kickbase hat keine offizielle Schnittstelle. Das Skript nutzt die inoffizielle API (Community-Doku: https://github.com/kevinskyba/kickbase-api-doc), liest nur und kann jederzeit aufhören zu funktionieren. Die Nutzung erfolgt auf eigenes Risiko.
