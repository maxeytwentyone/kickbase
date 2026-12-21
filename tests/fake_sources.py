"""Nachgebaute Antworten von OpenLigaDB, kicker-RSS und LigaInsider für Tests ohne Netz.

Die LigaInsider-Seite ist vereinfacht nachgebaut (Abschnitte wie auf ligainsider.de: voraussichtliche
Aufstellung, Vereins-News, "Gegen ... fehlen", Kader). Ändert LigaInsider seine Seiten, hilft dieser
Test nicht: Ob der Parser mit den echten Seiten klappt, zeigt das Log des täglichen Laufs
("LigaInsider: X von 18 Aufstellungen erkannt").
"""
import datetime as dt
import email.utils
import json


def _rss_date(hours_ago: int) -> str:
    """Datum relativ zu jetzt, damit die Meldungen nie aus dem 10-Tage-Fenster der News fallen."""
    return email.utils.format_datetime(dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours_ago), usegmt=True)


LINEUP = [("jonas-urbig", 26101, "Urbig"), ("josip-stanisic", 20102, "Stanišić"), ("dayot-upamecano", 1, "Upamecano"),
          ("min-jae-kim", 2, "Kim"), ("alphonso-davies", 3, "Davies"), ("aleksandar-pavlovic", 34001, "Pavlović"),
          ("leon-goretzka", 5, "Goretzka"), ("michael-olise", 37170, "Olise"), ("jamal-musiala", 7, "Musiala"),
          ("luis-diaz", 8, "Díaz"), ("harry-kane", 4828, "Kane")]

LI_BAYERN = """<html><body><script>var x='<a href="/fake_1/">x</a>';</script>
<h1>Voraussichtliche Aufstellung</h1><h2>FC Bayern München</h2><p>Heimspiel Fr. 08.01.2027 | 20:30 gegen <b>SV Werder Bremen</b></p>
<div class="pitch">""" + "".join(
    f'<a href="https://www.ligainsider.de/{slug}_{i}/"><img src="x.png"></a><a href="https://www.ligainsider.de/{slug}_{i}/">{name}</a>'
    for slug, i, name in LINEUP) + """</div>
<p>Letzte Aktualisierung: 14.12.2026</p><h3>Dein Tipp:</h3>
<h2>Aktuelle Themen des Vereins</h2>
<a href="/fc-bayern-muenchen/1/news/kimmich-nach-sperre-zurueck-12345/">Kimmich nach Sperre im Januar wieder dabei – Kompany plant fest</a>
<a href="/fc-bayern-muenchen/1/news/kurz/">kurz</a>
<h2>Gegen SV Werder Bremen fehlen</h2><table><tr><th>Spieler</th><th>Grund</th></tr>
<tr><td><a href="https://www.ligainsider.de/joshua-kimmich_5768/">Joshua Kimmich</a></td><td>Sperre</td><td><a href="/n/1">Rot gegen HSV</a></td><td>29.11.2026</td></tr>
<tr><td><a href="https://www.ligainsider.de/sven-ulreich_999/">Sven Ulreich</a></td><td>Muskuläre Probleme</td><td>01.12.2026</td></tr></table>
<h2>Ergebnisse und nächste Spiele</h2>
<h2>Kader Bayern</h2><h3>Torhüter</h3><a href="https://www.ligainsider.de/sven-ulreich_999/">Sven Ulreich</a>
<h3>Mittelfeldspieler</h3><a href="https://www.ligainsider.de/joshua-kimmich_5768/">Joshua Kimmich</a><a href="https://www.ligainsider.de/aleksandar-pavlovic_34001/">Aleksandar Pavlović</a>
<h2>Voraussichtliche Aufstellung und Ergebnisse</h2></body></html>"""

# Nach dem Spiel zeigt LigaInsider bis zur nächsten Prognose keine Aufstellung, Ausfälle und Kader aber schon.
# Ulreich ist hier wieder fit, Kimmich weiter gesperrt.
LI_BAYERN_NACH_SPIEL = (LI_BAYERN[:LI_BAYERN.index("<h1>Voraussichtliche Aufstellung</h1>")]
                        + LI_BAYERN[LI_BAYERN.index("<h3>Dein Tipp:</h3>"):]).replace(
    '<tr><td><a href="https://www.ligainsider.de/sven-ulreich_999/">Sven Ulreich</a></td><td>Muskuläre Probleme</td><td>01.12.2026</td></tr>', "")
assert "Ulreich</a></td>" not in LI_BAYERN_NACH_SPIEL and "jonas-urbig" not in LI_BAYERN_NACH_SPIEL

LI_BROKEN = "<html><body><h1>Wartungsarbeiten</h1></body></html>"
BAYERN = LI_BAYERN  # Tests können hier LI_BAYERN_NACH_SPIEL einsetzen

OLDB_MATCHES = json.dumps([
    {"group": {"groupOrderID": 13}, "team1": {"teamName": "FC Bayern München"}, "team2": {"teamName": "Borussia Dortmund"}, "matchIsFinished": True, "matchDateTimeUTC": "2026-12-12T17:30:00Z"},
    {"group": {"groupOrderID": 14}, "team1": {"teamName": "Bayer 04 Leverkusen"}, "team2": {"teamName": "FC Bayern München"}, "matchIsFinished": False, "matchDateTimeUTC": "2026-12-19T14:30:00Z"},
    {"group": {"groupOrderID": 15}, "team1": {"teamName": "Borussia Dortmund"}, "team2": {"teamName": "Bayer 04 Leverkusen"}, "matchIsFinished": False, "matchDateTimeUTC": "2027-01-08T19:30:00Z"},
    {"group": {"groupOrderID": 15}, "team1": {"teamName": "FC Bayern München"}, "team2": {"teamName": "SV 07 Elversberg"}, "matchIsFinished": False, "matchDateTimeUTC": "2027-01-09T14:30:00Z"},
])

OLDB_TABLE = json.dumps([
    {"teamName": "Borussia Dortmund", "shortName": "Dortmund", "points": 30, "goals": 23, "opponentGoals": 11, "matches": 13},
    {"teamName": "Bayer 04 Leverkusen", "shortName": "Leverkusen", "points": 28, "goals": 32, "opponentGoals": 19, "matches": 13},
    {"teamName": "FC Bayern München", "shortName": "Bayern", "points": 26, "goals": 30, "opponentGoals": 15, "matches": 13},
])

KICKER = f"""<?xml version="1.0"?><rss><channel><title>kicker</title>
<item><title>Schick trifft und trifft: Leverkusen jubelt</title><link>https://www.kicker.de/schick-1#omrss</link><description>Patrik Schick schnürt einen Doppelpack.</description><pubDate>{_rss_date(2)}</pubDate></item>
<item><title>Müller vor Rückkehr?</title><link>https://www.kicker.de/mueller-2</link><description>Ein Gerücht.</description><pubDate>{_rss_date(3)}</pubDate></item>
<item><title>Veerman bleibt Standardschütze beim BVB</title><link>https://www.kicker.de/veerman-3</link><description>Kovač lobt.</description><pubDate>{_rss_date(4)}</pubDate></item>
</channel></rss>"""


def fake_get(url: str, timeout: int = 30) -> bytes:
    """Ersatz für sources.get: liefert die nachgebauten Seiten statt echter Abrufe."""
    if "getmatchdata" in url:
        return OLDB_MATCHES.encode()
    if "getbltable" in url:
        return OLDB_TABLE.encode()
    if "kicker" in url:
        return KICKER.encode()
    if "fc-bayern-muenchen" in url:
        return BAYERN.encode()
    if "ligainsider" in url:
        return LI_BROKEN.encode()
    raise RuntimeError("Unerwartete URL im Test: " + url)
