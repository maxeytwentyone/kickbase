# Kickbase Transfer-Plan: Hinweise für Claude

Private Web-App von Max für Kickbase, das Bundesliga-Managerspiel. Er plant damit seinen Kader für den Soft-Reset in der Winterpause. Seine Liga hat 12 Manager, das Budget beträgt 200 Mio. Die Pause dauert vom 21.12.2026 bis Spieltag 15 am 8.–10.1.2027. Die App läuft als Home-Bildschirm-App auf seinem iPhone: https://maxeytwentyone.github.io/kickbase/

Max schreibt Deutsch und nutzt meist die Claude-App auf dem iPhone. Die Kickbase-Regeln kennt er, die musst du nicht erklären. Alle Texte in der App sind auf Deutsch.

## Feste Regeln

1. **Kickbase wird nur einmal täglich abgefragt, und nur aus der GitHub Action.** Max will, dass mit seinem Konto so wenig wie möglich auf Kickbase zugegriffen wird. Zugreifen dürfen nur der Tageslauf von `.github/workflows/kickbase-daten.yml` und Läufe, die Max selbst in GitHub startet. Den Tageslauf (`MODE=daily`) startet um 6:55 Uhr ein externer Wecker, den Max eingerichtet hat (`workflow_dispatch` mit `mode=daily`, siehe README). GitHubs Zeitplan (`55 6 * * *`, Zeitzone Europe/Berlin) bleibt als Ersatz. Der Tageslauf fragt Kickbase nur ab, wenn `updated` noch nicht von heute ist (deutsche Zeit). Sonst endet er vor dem Login. Bricht der erste Tageslauf vor dem Speichern ab (etwa bei HTTP 429), versucht es der zweite noch einmal. Diese Sperre bleibt drin.
   - Ruf Kickbase nie aus einer Session auf, also kein curl, WebFetch oder Skript gegen `*.kickbase.com`. `scripts/fetch_kickbase.py` bricht außerhalb von GitHub Actions ab, sobald es gegen das echte Kickbase laufen soll. Diese Sperre (`guard_real_api`) bleibt drin.
   - Starte die Action nicht und starte sie auch nicht neu (`gh workflow run`, `gh run rerun`, `workflow_dispatch` über die API). Füg dem Workflow keine neuen Auslöser hinzu, also kein push, kein pull_request und keine weiteren Crons. Richte auch keinen Wecker ein, das macht Max selbst.
   - Mehr Kickbase-Abfragen pro Lauf nur nach Rückfrage bei Max. Zurzeit sind es etwa 45 pro Lauf: Login, 18 Vereinsseiten, Transfermarkt und bis zu 25 Spielerprofile. Nach jedem abgeschlossenen Spieltag kommen einmal 18 Teamcenter-Seiten dazu. Die Zahl steht am Ende des Logs.
   - `.claude/settings.json` sperrt die passenden Befehle zusätzlich. Nimm keine Kickbase-Domain in die Netzwerkfreigaben der Cloud-Umgebung auf.
2. **Das Repo ist öffentlich, die Action-Logs auch.** Zugangsdaten, Liga- und Managernamen sowie E-Mail-Adressen gehören weder in Code noch in Daten, Logs (print) oder Commit-Messages. Die Secrets `KICKBASE_EMAIL`, `KICKBASE_PASSWORD` und `KICKBASE_LEAGUE` liegen nur in GitHub und sind in Sessions nicht verfügbar. Max legt sie selbst an unter Settings → Secrets and variables → Actions.
3. **Die App greift nie auf Kickbase zu.** Sie liest nur `data/*.json` und rechnet überall mit dem Stand des täglichen Laufs.
4. **`data/` schreibt nur die Action.** Ändere die Dateien nicht von Hand und committe sie nicht, sonst gibt es Konflikte mit den täglichen Daten-Commits.
5. **Max' Plan liegt nur auf seinem iPhone**, im localStorage unter `kickbase-plan-v1`, mit Backup per Export. Wenn du das Format änderst, müssen alte Pläne und Backups weiter laden.
6. **Behaupte über Spieler nichts aus dem Gedächtnis**, etwa zu Sperren, Verletzungen, Rollen oder Wechseln. Prüf vorher Status, `ls`/`lr` und `data/news.json`, bei Bedarf auch das Web. Beispiel: Kimmich war im Dezember gesperrt, ist nach der Pause aber wieder spielberechtigt.

## Wenn Max nach einem Spieler fragt

Max erwartet eine gründliche Recherche vor dem ersten Urteil, nicht nur Schnitt, Marktwert und App-Score (Rückmeldung vom 23.12.2026). Geh vor einer Empfehlung alle Punkte durch, mit `data/` und Websuche:

1. **Einsätze:** Starts und Einwechslungen trennen (`g` gegen `tp`/`ap`). Kurze Einsätze drücken den Schnitt.
2. **Grund für den Schnitt:** Verletzung, Sperre, neue Rolle oder wirklich schwach? Dazu die letzten 2–3 Saisons: Einsätze, Minuten, Tore, Vorlagen.
3. **Rolle:** Wo hat er zuletzt gespielt, welche Positionen kann er, wer konkurriert, wer fällt wie lange aus? Was passiert, wenn alle fit sind?
4. **Verein:** Was holen vergleichbare Spieler im selben Team? Spieler von Spitzenteams haben mehr Potenzial.
5. **Verletzungen:** Häufigkeit und Schwere, nicht nur der aktuelle Status.
6. **Programm:** Gegner und Zahl der Spiele im gefragten Zeitraum nachzählen.
7. **Marktwert:** Verlauf und warum er gerade so steht. Vergleich mit Spielern in ähnlicher Rolle.
8. **Preis in der Liga:** Knappheit (12 Manager), übliche Aufschläge, Ablaufzeit. Alternativen zählen nur, wenn sie zu haben sind.
9. **Vertrag und Wechselgerüchte.**

Dann ein klares Gebot mit Obergrenze, die Gründe und was unsicher ist. Ändert sich das Urteil nach einem Einwand, sag, welche neue Tatsache den Ausschlag gibt.

**Kickbase-Grundlagen** (von Ratgeberseiten, nicht offiziell geprüft, Stand 23.12.2026): Tore zählen nach der tatsächlich gespielten Position (TW 120, ABW 100, MF 90, ST 80). Marktwerte ändern sich täglich gegen 22 Uhr, vor allem durch Nachfrage. Wer beim Anpfiff des ersten Spiels eines Spieltags im Minus ist, bekommt für den Spieltag keine Punkte.

## Aufbau

| Datei | Inhalt |
| --- | --- |
| `index.html` | Die ganze App: HTML, CSS und JS in einer Datei, ohne Build und ohne Abhängigkeiten |
| `sw.js` | Service Worker (network-first). Bei Änderungen an der App `CACHE` hochzählen, zurzeit `kickbase-v15` |
| `manifest.webmanifest`, `icon-*.png`, `.nojekyll` | Home-Bildschirm-App und GitHub Pages |
| `scripts/fetch_kickbase.py` | Täglicher Abruf, nur mit der Standardbibliothek. Die Kickbase-API ist inoffiziell, Community-Doku: https://github.com/kevinskyba/kickbase-api-doc |
| `scripts/sources.py` | Quellen ohne Kickbase-Konto: OpenLigaDB (Spielplan, Tabelle), kicker-RSS und die LigaInsider-Vereinsseiten (voraussichtliche Aufstellung, Ausfälle, News, 2 s Pause pro Seite) |
| `data/` | `players.json`, `history.json` (Marktwerte, 21 Tage), `fixtures.json`, `form.json` (Punkte der letzten 6 Spieltage), `news.json` (10 Tage) |
| `tests/` | Tests ohne Netz, siehe unten |

### data/players.json

`{v, updated, market_updated, teams: {Vereins-ID: Name}, players: [...], market: [...], fmd: [Spieltage der Form], li: {Vereins-ID: {d, s}}}`

- **Spieler:** `id`, `n` (voller Name), `ln` (Nachname), `t` (Vereins-ID), `pos` (1 TW, 2 ABW, 3 MF, 4 ST), `st` (Status), `mv` (Marktwert), `d` (Änderung seit gestern), `mvt` (Trend 0/1/2), `ap` (Punkteschnitt), `tp` (Gesamtpunkte), `g` (`smc` aus dem Profil, sehr wahrscheinlich nur Startelf-Einsätze; alle Einsätze = `tp`/`ap`), `sx` (Statustext), `dts` (Profil vom), `apd` (Schnitt beim Laden des Profils), `w`/`wd` (Marktwert-Änderung über `wd` Tage, höchstens 7), `ls` (LigaInsider: 1 Startelf, 0 Kader, −1 fehlt, null keine Aussage), `lr` (Grund), `lu` (LigaInsider-Pfad), `f` (Punkte der letzten Spieltage).
- **Markt:** `id`, `prc` (Preis), `exp` (Ablauf), `kb` (true = von Kickbase gelistet). Managernamen werden nicht gespeichert.
- **Aufstellungen (`li`):** je Verein die geltende voraussichtliche Startelf von LigaInsider, `s` = Kickbase-IDs, `d` = Datum (deutsche Zeit), an dem sie zuletzt auf der Seite stand. Nach seinem Spiel zeigt LigaInsider für einen Verein bis zur nächsten Prognose keine Aufstellung (in der Winterpause wochenlang). Dann behält `apply_lineups` die letzte, `ls` = 1 kommt aus `s`. Ausfälle (`ls` −1, `lr`) kommen immer von der aktuellen Seite. Fehlt einem Verein `li` ganz, holt `recover_lineups` die letzte aus der git-Historie (die Action checkt dafür 30 Commits aus).
- **Status:** 0 fit, 1 verletzt, 2 angeschlagen, 4 Aufbautraining, 8 Rot, 16 Gelb-Rot, 32 Gelb-Sperre, 128 nicht mehr in der Liga, 256 abwesend.

### App (index.html)

- **Tabs:** Transfers (`#plan`), Spieler (`#spieler`), Aufstellung (`#aufstellung`). Dialoge: `dlg` (Spieler, alle Details), `sdlg` (Budget & Backup), `pdlg` (Platz wählen: Suche, dann Geplant/Gekauft mit Kaufpreis), `cdlg` (Spielerblatt, überall: Transfers, Spieler-Tab, Aufstellung; „Details“ öffnet `dlg`), `odlg` (Team auffüllen).
- **Kader:** gekaufte Spieler (`status` 'Gekauft') und geplante (`sq` true), höchstens `SQMAX` = 15: 11 auf dem Feld, der Rest auf der Bank. Unter dem Feld stehen alle Kaderspieler wie in Kickbase nach Position (`#kader`), „Hinzufügen“ setzt einen Spieler auf die Bank. Ist der Kader voll, lässt die App keinen 16. zu (`FULL`). **Wunschspieler:** Stern (`wish`), ohne Rang und ohne Grenze. Der Transfers-Tab zeigt oben „Jetzt auf dem Transfermarkt“ (Wunsch- und geplante Spieler, die gelistet sind), dann die Wunschspieler, dann „Beobachtet“ (alle übrigen Plan-Spieler außerhalb des Kaders). **Ersatz:** `altFor` = Ersatz für einen geplanten Spieler, festgelegt im Spielerblatt. „Verloren“ (`lose`) nimmt den Spieler aus dem Kader und setzt den Ersatz auf seinen Platz. Alte Pläne laden weiter: `load` macht aus `rank` einen Wunschspieler und aus jedem aufgestellten Spieler einen Kaderspieler. `rank`, `set.topN` und `set.top3` (früher Top-Ziele und Topf) nutzt die App nicht mehr.
- **Höchstens 2 pro Verein:** Max' Liga erlaubt höchstens `set.clubMax` (Standard 2, im Budget-Dialog änderbar) Spieler eines Bundesliga-Vereins im Kader, gekauft und geplant zusammen. `clubBlock` sperrt jeden Weg in den Kader (Auswahl, Spielerblatt, Spieler-Dialog, Ersatz bei „Verloren“) mit Hinweis. In der Auswahl stehen Spieler voller Vereine ausgegraut am Ende. „Team auffüllen“ lässt volle Vereine weg und wirft bei Verstößen den schwächsten neuen Spieler des Vereins raus und rechnet neu. Der Spieltags-Check warnt, wenn der Kader schon zu viele hat.
- **Schnell wieder raus:** Nach „Team auffüllen“ und nach jedem Entfernen erscheint unten „Rückgängig“ (`snap`/`snapDone`, Stand von `players` und `lu`, gilt nur, bis wieder gespeichert wird: Zähler `saves`). „Bearbeiten“ über der Kaderliste (`ui.kEdit`) zeigt „Entfernen“ bei geplanten Spielern und „Alle Vorschläge raus“ / „Alle geplanten raus“. `rmPlan` nimmt Vorschläge aus „Team auffüllen“ (Notiz `AUTO`, kein Wunsch, kein Ersatz) ganz aus dem Plan, alle anderen landen unter „Beobachtet“.
- **Startplan (`SEED`):** Drei Wunschspieler, aufgestellt und damit geplant, mit je einem Ersatz. **Standardwerte (`DEF`):** Budget 200 Mio, Konkurrenz-Aufschlag `ov` 25 Mio für Favoriten und `ovb` 5 % für unbekannte Spieler. In Max' Liga zahlen die Konkurrenten für Favoriten oft 15–30 Mio über Marktwert und kennen alle News. Er sucht deshalb massiv unterbewertete Spieler.
- **Aufstellung (`renderLU`):** Hier passiert das meiste. Gekauft = Plan-Spieler mit `status` 'Gekauft' und `paid` (grün, Kaufpreis), geplant = Kaderspieler mit `sq`, Status Beobachten oder Geboten (blau gestrichelt, Max-Gebot `bid`). Restbudget = `bal()` = Budget + Verkäufe (`salesNet`) − Summe der Kaufpreise aller gekauften Spieler (wie „Übrig“ im Transfers-Tab), „Danach übrig“ zieht alle geplanten Kaderspieler ab, auch die auf der Bank. Leerer Platz → `pdlg` (`openPick`, Modus slot, bench oder alt): dein Kader, Wunschspieler und beobachtete, darunter alle Spieler der Position nach Score. Neue Spieler landen als normale Plan-Spieler in `players`. Das Speicherformat bleibt v1, dazu kommen nur die optionalen Felder `sq` und `wish` sowie `set.sales` (Verkäufe: `{n, kb, paid, sold, d}`). Spieler antippen → `cdlg` (`openC`; ein Kickbase-Spieler außerhalb des Plans kommt erst mit der ersten Aktion hinein, `ensureP`): Preis, Punkte, Ø Punkte, Score, Fitness/Startelf, Gewinn seit Kauf, Marktwertverlauf (`chartHtml` aus `history.json`), nächste 3 Gegner (`oppHtml`, Farbe nach `mFac`), Umschalter Beobachten/Geplant/Gekauft, bei geplanten Stern, Ersatz und „Verloren“, dazu Austauschen, Bank/Aufstellen und bei gekauften „Verkaufen“ mit Verkaufspreis (Eintrag in `set.sales`, Liste und Löschen im Budget-Dialog), bei geplanten „Aus dem Kader nehmen“. Über dem Feld steht der Check vor dem Spieltag (`mdIssues`: freie Plätze, Ausfälle, Fraglich, Bank-Prognose, noch nicht gekaufte Spieler auf dem Feld, Budget im Minus). In der Kaderliste stehen Gewinn seit Kauf und „Verkaufen?“ (`sellWhy`: verletzt, Marktwert fällt seit Tagen, Bank-Prognose). „Freie Plätze mit der Bank füllen“ stellt passende Bankspieler auf. Formation über `#luForm` (natives Auswahlfeld). „Team auffüllen“ lässt alle aufgestellten Spieler stehen (`fixedSet`), rechnet den ganzen Kader ins Budget, nimmt Bankspieler ohne Mehrkosten mit und sperrt „Übernehmen“, wenn der Kader über 15 käme.
- **Heute (`renderToday`, `#today` oben im Transfers-Tab):** Kaderwert mit Änderung seit gestern, seit 7 Tagen und seit Kauf, Ausfälle und Fraglich im Kader, Wunschspieler auf dem Markt, Verkaufskandidaten, nächster Spieltag mit Zahl der Hinweise, größte Marktwertsprünge, News unter 36 Stunden zu Kader- und Wunschspielern. Die App lädt `history.json` mit (`KB.hist`, Cache `kickbase-history-v1`).
- **Einsatzchance (`availOf`, `chanceOf`, `chanceWhy`):** ein Modell für alle Spieler, auch ohne Profil. Grundwert = Anteil der Einsätze laut Profil (`g`), ohne Profil geschätzt aus Marktwert und Schnitt (`POP`), bei nie eingesetzten Spielern 0,05. Die Einsätze an den letzten Spieltagen aus `form.json` (`recentOf`: n von N) zählen mit dem Gewicht N/(N+3), bei Spielern mit Profil heben sie den Wert nur an. LigaInsider: Startelf 95 %, im Kader ohne Startelf 0,1 + 0,6 × Grundwert, fehlt wie bisher. Angezeigt auf 5 % gerundet als „Einsatz ~X %“ (Spielerblatt mit Begründung, Auswahl, Spieler-Tab mit Sortierung „Einsatzchance“ und Filter „bis 1 Mio“). Der Score bleibt auf Spieler mit Profil beschränkt (`expPts`). Profile (`g`, `tp`) lädt das Skript seit dem 21.12. für alle eingesetzten Spieler (Schnitt ≠ 0), 25 pro Lauf, abwechselnd Stammkandidaten (Schnitt ab 40) und Ergänzungsspieler darunter (`details_queue`). Mit Profil kommen auch die billigen Spieler in den Score-Pool, die Scores verschieben sich dadurch etwas.
- **Spielerauswahl (`renderPick`):** Sortierung Score, Einsatzchance oder „Bis 1 Mio“ (alle Spieler bis 1 Mio Marktwert, nach Einsatzchance, Gleichstand nach Schnitt). Keine harte Grenze mehr, „weitere anzeigen“ lädt nach.
- **Startelf-Prognose:** Im Spielerdialog steht „letzte Prognose vom TT.MM.“, wenn die Aufstellung des Vereins älter ist als der Datenstand (`liOld`).
- **Bewertung (`calcMB`, `signals`):** Die erwarteten Punkte ergeben sich aus dem geschrumpften Schnitt, der Form, der Startelf-Chance (LigaInsider, Status) und dem Programm. Das Programm ist die Gegnerstärke aus OpenLigaDB für 1, 3 oder 5 Partien ab `PLAN_FROM` = 2026-12-21. Daraus berechnet die App den Score (in der App nur „Score“, im Code Moneyball: `MB`, `calcMB`), Beliebtheit, realistischen Preis (`overpay`, `expPrice`) und den Geheimtipp-Score, nach dem standardmäßig sortiert wird. Dazu kommen Signale wie „Neue Rolle“.
- **Team auffüllen (`solveOpt`):** Rucksack-DP je Position, kombiniert über alle Formationen. Nimmt alle Spieler, auch ohne Profil (`expAny` = `rateAny` × Einsatzchance × Programm, `rateAny` schrumpft den Schnitt ohne Profil stark Richtung 60). Rechnet standardmäßig mit realistischen Preisen.
- **Formationen:** 4-4-2, 4-2-4, 3-4-3, 4-3-3, 5-3-2, 3-5-2, 5-4-1, 4-5-1, 3-6-1, 5-2-3.
- **Vereinsfarben (`CLUBS`, `avS`):** Die Kreise mit den Initialen (Spielfeld, Kader, Auswahl, Team auffüllen) haben Grund-, Schrift- und Ringfarbe des Vereins, erkannt am Vereinsnamen. Gekauft = grüner Haken, geplant = blau gestrichelter Ring. Bewusst keine Fotos oder Logos von LigaInsider oder Kickbase: Repo und App sind öffentlich.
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

## Stand und offene Punkte (21.12.2026)

- **App:** Seit dem 21.12. gibt es statt Top-Zielen und Topf den Kader (15) mit Wunschspielern und Ersatz, dazu Heute-Überblick, Spieltags-Check, Verkäufe und ein einheitliches Spielerblatt. Eine Benachrichtigung bei Wunschspielern auf dem Markt gibt es nicht: Die Wunschliste liegt nur auf dem iPhone, die Action kennt sie nicht. Max will sie nicht (21.12.2026), schlag sie nicht wieder vor. Die Marktanzeige für Wunschspieler bleibt leer, bis `KICKBASE_LEAGUE` gesetzt ist.

- **Startzeit:** GitHub startet geplante Läufe zurzeit 5–10 Stunden zu spät, vom 17. bis 20.12. etwa zwischen 12 und 13 Uhr statt um 7 Uhr. Das liegt an GitHub (laut Doku keine Garantie, bei Last verzögert oder ausgelassen), nicht am Workflow. Deshalb gibt es den externen Wecker mit `mode=daily`, Anleitung im README. Ob Max ihn eingerichtet hat, zeigen die Läufe: Event `workflow_dispatch` gegen 6:55 Uhr. Der spätere Ersatzlauf von GitHub endet dann mit „Tageslauf: Kickbase wurde heute schon abgefragt“.
- **LigaInsider-Aufstellungen:** Der Rückgang am 19./20.12. (16, dann 6 von 18) war kein Parser-Fehler. LigaInsider zeigt nach dem Spiel eines Vereins keine Aufstellung mehr: Am 19.12. fehlten genau Bayern und Bremen (Freitagsspiel), am 20.12. hatten nur die 6 Sonntagsvereine noch eine. Seit dem 21.12. behält das Skript die letzte erkannte Aufstellung je Verein (`li`). Für die Winterpause holt es sie beim ersten Lauf aus der git-Historie (Bayern/Bremen 18.12., Samstag 19.12., Sonntag 20.12.).
- **Offen:** Die App behandelt `g` als alle Einsätze („Ø aus 3 Spielen“, „3 Einsätze in der Saison“, Einsatzchance, vermutlich auch der Score). Am 23.12. lag `tp`/`ap` bei 161 von 240 Profilen klar über `g`. Max ist gefragt, ob das korrigiert werden soll.
- **Offen:** Die „Startelf“ von LigaInsider ist zu groß: Je Verein stehen 10–16 Spieler mit `ls` = 1, im Schnitt 13 statt 11 (Bayern am 18.12.: 16, davon 8 Abwehrspieler). Vermutlich liest der Parser die Alternativen je Position mit, die LigaInsider in der Aufstellung zeigt. Zu klären an einer echten Vereinsseite, sobald die Prognosen für Spieltag 15 Anfang Januar erscheinen. www.ligainsider.de ist in Cloud-Sessions normalerweise gesperrt.
- `KICKBASE_LEAGUE` hat Max am 21.12.2026 angelegt (Wert: Teil des Liganamens). Es passt: Der Lauf vom 22.12. hat 22 Spieler vom Transfermarkt geholt. Den geplanten Lauf vom 21.12. hat GitHub ganz ausfallen lassen, der vom 22.12. kam um 14 Uhr.
- Spielerprofile: 25 pro Lauf, am 20.12. waren 175 von 296 Kandidaten erfasst.
- Form gibt es bisher nur für Spieltag 13. Spieltag 14 kommt mit dem ersten Lauf nach dem 20.12.
- Die Action nutzt seit dem 21.12. `actions/checkout@v7` und `actions/setup-python@v7` (Node 24).
