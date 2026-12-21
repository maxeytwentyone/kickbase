"""Externe Quellen ohne Kickbase-Konto: Spielplan/Tabelle (OpenLigaDB), News (kicker-RSS)
und voraussichtliche Aufstellungen + Vereins-News (LigaInsider-Vereinsseiten).

Alles nur lesend, einmal täglich im 7-Uhr-Lauf, mit Pausen zwischen den Abrufen.
Gespeichert werden nur abgeleitete Fakten (wer voraussichtlich startet, wer fehlt und warum)
sowie Schlagzeilen mit Link auf den Originalartikel.
"""
from __future__ import annotations

import datetime as dt
import email.utils
import hashlib
import json
import re
import time
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

UA = "kickbase-plan/1.0 (private)"

# LigaInsider-Vereinsseiten, zugeordnet über ein Stichwort im Kickbase-Vereinsnamen
LIGAINSIDER = [
    ("bayern", "fc-bayern-muenchen/1"), ("dortmund", "borussia-dortmund/14"), ("leipzig", "rb-leipzig/1311"),
    ("stuttgart", "vfb-stuttgart/12"), ("hoffenheim", "tsg-hoffenheim/10"), ("leverkusen", "bayer-04-leverkusen/4"),
    ("freiburg", "sc-freiburg/18"), ("frankfurt", "eintracht-frankfurt/3"), ("augsburg", "fc-augsburg/21"),
    ("mainz", "1-fsv-mainz-05/17"), ("union", "1-fc-union-berlin/1246"), ("gladbach", "borussia-moenchengladbach/5"),
    ("hamburg", "hamburger-sv/9"), ("koln", "1-fc-koeln/15"), ("bremen", "sv-werder-bremen/2"),
    ("schalke", "fc-schalke-04/13"), ("elversberg", "sv-07-elversberg/1331"), ("paderborn", "sc-paderborn-07/1249"),
]
KEYWORDS = [k for k, _ in LIGAINSIDER]
KICKER_RSS = "https://newsfeed.kicker.de/news/bundesliga"

# Nachnamen, die auch normale Wörter sind: nur mit Vor- und Nachnamen oder Verein im Text zuordnen
COMMON = {"wolf", "koch", "klein", "braun", "lange", "sommer", "fischer", "weber", "becker", "schmidt", "schneider",
          "meyer", "wagner", "schulz", "hoffmann", "richter", "neumann", "schwarz", "zimmermann", "hartmann", "kruger",
          "werner", "lehmann", "kohler", "jung", "stark", "frei", "baum", "berg", "kraft", "winter", "may", "hahn",
          "vogt", "fuchs", "busch", "roth", "lang", "beck", "engel", "adam", "martin", "paul", "silva", "santos",
          "costa", "pereira", "kind", "held", "schutz", "nagel", "bauer", "bender", "otto", "ernst", "sane"}


def norm(s: str | None) -> str:
    s = unicodedata.normalize("NFD", str(s or ""))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower().replace("ø", "o").replace("ß", "ss")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


def team_key(name: str) -> str | None:
    n = norm(name)
    return next((k for k in KEYWORDS if k in n), None)


def get(url: str, timeout: int = 30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "de-DE,de;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def iso(t: dt.datetime) -> str:
    return t.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def season_year(t: dt.datetime | None = None) -> int:
    t = t or now()
    return t.year if t.month >= 7 else t.year - 1


# ---------------------------------------------------------------- OpenLigaDB: Spielplan und Tabelle

def fetch_openligadb(kb_teams: dict[str, str]) -> dict:
    """Spielplan + Tabelle, auf Kickbase-Vereins-IDs umgeschlüsselt."""
    year = season_year()
    matches = json.loads(get(f"https://api.openligadb.de/getmatchdata/bl1/{year}"))
    time.sleep(1)
    table = json.loads(get(f"https://api.openligadb.de/getbltable/bl1/{year}"))
    kb_by_key = {team_key(n): tid for tid, n in kb_teams.items() if team_key(n)}

    def kb_id(team: dict) -> str | None:
        return kb_by_key.get(team_key(team.get("teamName") or "") or team_key(team.get("shortName") or ""))

    teams: dict[str, dict] = {}
    for row in table:
        tid = kb_id(row)
        if not tid:
            continue
        m = max(int(row.get("matches") or 0), 1)
        teams[tid] = {"ppg": round(int(row.get("points") or 0) / m, 3), "gf": round(int(row.get("goals") or 0) / m, 3),
                      "ga": round(int(row.get("opponentGoals") or 0) / m, 3), "m": int(row.get("matches") or 0)}
    fixtures: dict[str, list] = {tid: [] for tid in kb_teams}
    finished_by_md: dict[int, list[bool]] = {}
    for mt in matches:
        md = int((mt.get("group") or {}).get("groupOrderID") or 0)
        t1, t2 = kb_id(mt.get("team1") or {}), kb_id(mt.get("team2") or {})
        fin = bool(mt.get("matchIsFinished"))
        finished_by_md.setdefault(md, []).append(fin)
        if not t1 or not t2 or fin:
            continue
        when = mt.get("matchDateTimeUTC") or mt.get("matchDateTime")
        fixtures.setdefault(t1, []).append({"md": md, "dt": when, "o": t2, "h": 1})
        fixtures.setdefault(t2, []).append({"md": md, "dt": when, "o": t1, "h": 0})
    for tid in fixtures:
        fixtures[tid] = sorted(fixtures[tid], key=lambda f: (f["md"], f["dt"] or ""))[:8]
    done = [md for md, fl in finished_by_md.items() if fl and all(fl)]
    unmapped = sum(1 for row in table if not kb_id(row))
    print(f"OpenLigaDB: {len(teams)} Vereine in der Tabelle, letzter abgeschlossener Spieltag {max(done) if done else '–'}"
          + (f", {unmapped} Vereine nicht zugeordnet" if unmapped else ""))
    return {"season": year, "teams": teams, "next": fixtures, "last_md": max(done) if done else None,
            "avg_ppg": round(sum(t["ppg"] for t in teams.values()) / max(len(teams), 1), 3)}


# ---------------------------------------------------------------- kicker-RSS

def fetch_kicker() -> list[dict]:
    root = ET.fromstring(get(KICKER_RSS))
    items = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip().split("#")[0]
        desc = re.sub(r"<[^>]+>", " ", it.findtext("description") or "")
        pub = it.findtext("pubDate")
        try:
            when = iso(email.utils.parsedate_to_datetime(pub)) if pub else iso(now())
        except (TypeError, ValueError):
            when = iso(now())
        if title and link.startswith("https://"):
            items.append({"t": title, "u": link, "d": when, "s": "kicker", "x": " ".join(desc.split())[:400]})
    print(f"kicker: {len(items)} Meldungen")
    return items


# ---------------------------------------------------------------- LigaInsider

PLAYER_RE = re.compile(r"^(?:https?://www\.ligainsider\.de)?/([a-z0-9-]+)_(\d+)/?(?:[?#].*)?$")


class _Tokens(HTMLParser):
    """Zerlegt HTML in eine Folge aus Texten ('t', text) und Links ('a', href, text)."""

    BLOCK = {"br", "p", "div", "td", "tr", "li", "h1", "h2", "h3", "h4", "h5", "th", "table", "section", "ul"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.toks: list[tuple] = []
        self._href: str | None = None
        self._buf: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self._skip += 1
        elif tag == "a":
            self._href = dict(attrs).get("href") or ""
            self._buf = []

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self._skip = max(0, self._skip - 1)
        elif tag == "a" and self._href is not None:
            self.toks.append(("a", self._href, " ".join("".join(self._buf).split())))
            self._href = None

    def handle_data(self, data):
        if self._skip:
            return
        if self._href is not None:
            self._buf.append(data)
        else:
            t = " ".join(data.split())
            if t:
                self.toks.append(("t", t))


def _find(toks, start, pred):
    for i in range(start, len(toks)):
        if toks[i][0] == "t" and pred(toks[i][1].lower()):
            return i
    return None


def parse_ligainsider(html: str) -> dict:
    """Liest aus einer LigaInsider-Vereinsseite: voraussichtliche Startelf, fehlende Spieler mit Grund,
    Kader und Vereins-News. Gibt Listen mit (slug, id, Text) zurück."""
    p = _Tokens()
    p.feed(html)
    toks = p.toks

    def players(a, b):
        out, seen = [], set()
        for tok in toks[a:b]:
            if tok[0] != "a":
                continue
            m = PLAYER_RE.match(tok[1])
            if m and m.group(2) not in seen:
                seen.add(m.group(2))
                out.append({"slug": m.group(1), "lid": m.group(2), "txt": tok[2]})
            elif m and tok[2]:  # Bild-Link zuerst, Namens-Link danach: Text nachtragen
                for o in out:
                    if o["lid"] == m.group(2) and not o["txt"]:
                        o["txt"] = tok[2]
        return out

    res = {"start": [], "absent": [], "squad": [], "news": []}
    s = _find(toks, 0, lambda t: "voraussichtliche aufstellung" in t)
    if s is not None:
        e = _find(toks, s + 1, lambda t: "letzte aktualisierung" in t or "dein tipp" in t or "aktuelle themen" in t)
        res["start"] = players(s + 1, e if e is not None else min(len(toks), s + 400))
    n = _find(toks, 0, lambda t: "aktuelle themen" in t)
    f = _find(toks, (n or 0), lambda t: bool(re.search(r"\bfehlen\b", t)))
    if n is not None:
        end = f if f is not None else min(len(toks), n + 200)
        seen = set()
        for tok in toks[n + 1:end]:
            if tok[0] == "a" and len(tok[2]) >= 25 and not PLAYER_RE.match(tok[1]) and tok[1] not in seen:
                seen.add(tok[1])
                url = tok[1] if tok[1].startswith("http") else "https://www.ligainsider.de" + tok[1]
                res["news"].append({"t": tok[2], "u": url})
    if f is not None:
        e = _find(toks, f + 1, lambda t: t.startswith("ergebnisse") or t.startswith("kader"))
        e = e if e is not None else min(len(toks), f + 300)
        cur = None
        for tok in toks[f + 1:e]:
            if tok[0] == "a":
                m = PLAYER_RE.match(tok[1])
                if m:
                    if cur and cur["lid"] == m.group(2):
                        cur["txt"] = cur["txt"] or tok[2]
                        continue
                    cur = {"slug": m.group(1), "lid": m.group(2), "txt": tok[2], "why": ""}
                    res["absent"].append(cur)
            elif tok[0] == "t" and cur and not cur["why"] and len(tok[1]) <= 60 and not re.match(r"^\d", tok[1]):
                cur["why"] = tok[1]
    k = _find(toks, 0, lambda t: t.startswith("kader"))
    if k is not None:
        e = _find(toks, k + 1, lambda t: "voraussichtliche aufstellung und" in t)
        res["squad"] = players(k + 1, e if e is not None else len(toks))
    return res


def match_li_to_kb(li: dict, kb_players: list[dict]) -> dict[str, dict]:
    """Ordnet LigaInsider-Spieler den Kickbase-Spielern desselben Vereins zu (Name im Link bzw. Text)."""
    out = {}
    for x in li:
        slug = x["slug"].replace("-", " ")
        txt = norm(x.get("txt"))
        cand = [k for k in kb_players
                if norm(k.get("ln")) and (slug.endswith(" " + norm(k.get("ln"))) or slug == norm(k.get("ln"))
                                         or txt == norm(k.get("ln")) or (norm(k.get("n")) and norm(k.get("n")) == slug))]
        if len(cand) > 1:
            cand = [k for k in cand if norm(k.get("n")) == slug] or cand[:0]
        if len(cand) == 1:
            out[cand[0]["id"]] = x
    return out


def fetch_ligainsider(kb_teams: dict[str, str], players: list[dict], delay: float = 2.0) -> tuple[dict, list[dict], dict]:
    """Gibt (Status je Kickbase-Spieler, Vereins-News, Info) zurück. Status: ls 1 = voraussichtliche Startelf,
    0 = im Kader, -1 = fehlt (lr = Grund), None = keine Aussage; lu = LigaInsider-Pfad des Spielers.
    Info: "fetched" = Vereine, deren Seite geladen wurde, "lineup" = Vereins-ID -> Kickbase-IDs der
    voraussichtlichen Startelf, nur für Vereine, bei denen LigaInsider gerade eine Aufstellung zeigt.
    Nach dem Spiel eines Vereins zeigt LigaInsider bis zur nächsten Prognose keine an (in der Winterpause
    wochenlang). Die zuletzt erkannte behält fetch_kickbase.apply_lineups."""
    by_team: dict[str, list[dict]] = {}
    for p in players:
        by_team.setdefault(p.get("t"), []).append(p)
    status: dict[str, dict] = {}
    news: list[dict] = []
    info: dict = {"fetched": set(), "lineup": {}}
    ok = 0
    for tid, name in kb_teams.items():
        key = team_key(name)
        path = dict(LIGAINSIDER).get(key or "")
        if not path:
            continue
        try:
            html = get(f"https://www.ligainsider.de/{path}/").decode("utf-8", "replace")
        except Exception as e:  # einzelne Seite darf fehlen
            print(f"LigaInsider: {key} nicht erreichbar ({type(e).__name__})")
            time.sleep(delay)
            continue
        time.sleep(delay)
        info["fetched"].add(tid)
        li = parse_ligainsider(html)
        team_players = by_team.get(tid, [])
        squad = match_li_to_kb(li["squad"] + li["start"] + li["absent"], team_players)
        start = match_li_to_kb(li["start"], team_players)
        absent = match_li_to_kb(li["absent"], team_players)
        if len(li["start"]) < 9:  # Aufstellung nicht erkannt: nichts behaupten
            start = {}
        else:
            ok += 1
        lineup_ok = bool(start)
        if lineup_ok:
            info["lineup"][tid] = sorted(start)
        for pid, x in squad.items():  # ohne erkannte Aufstellung: nur Link, keine Aussage zur Startelf
            status[pid] = {"ls": 0 if lineup_ok else None, "lr": "", "lu": f"{x['slug']}_{x['lid']}"}
        for pid in start:
            status.setdefault(pid, {"lu": f"{start[pid]['slug']}_{start[pid]['lid']}"}).update({"ls": 1, "lr": ""})
        for pid, x in absent.items():
            status.setdefault(pid, {"lu": f"{x['slug']}_{x['lid']}"}).update({"ls": -1, "lr": x.get("why", "")[:60]})
        for item in li["news"][:8]:
            news.append({"t": item["t"], "u": item["u"], "d": iso(now()), "s": "LigaInsider", "tm": tid, "x": ""})
    print(f"LigaInsider: {ok} von {len(kb_teams)} Aufstellungen erkannt, {len(status)} Spieler zugeordnet, {len(news)} Vereins-News")
    return status, news, info


# ---------------------------------------------------------------- News den Spielern zuordnen

def match_news(items: list[dict], players: list[dict], teams: dict[str, str]) -> None:
    by_ln: dict[str, list[dict]] = {}
    for p in players:
        ln = norm(p.get("ln"))
        if len(ln) >= 4:
            by_ln.setdefault(ln, []).append(p)
    team_words = {tid: team_key(n) for tid, n in teams.items()}
    for it in items:
        text = " " + norm(it["t"] + " " + it.get("x", "")) + " "
        hits = []
        for ln, cand in by_ln.items():
            if f" {ln} " not in text:
                continue
            if it.get("tm"):  # Vereins-News: nur Spieler dieses Vereins
                cand = [p for p in cand if p.get("t") == it["tm"]]
            full = [p for p in cand if norm(p.get("n")) != ln and f" {norm(p.get('n'))} " in text]
            if full:
                hits += full
                continue
            if ln in COMMON or len(cand) > 1:
                cand = [p for p in cand if team_words.get(p.get("t")) and f" {team_words[p.get('t')]}" in text]
            if len(cand) == 1 and (ln not in COMMON or it.get("tm") or team_words.get(cand[0].get("t"), "") in text):
                hits.append(cand[0])
        it["p"] = sorted({p["id"] for p in hits})


def merge_news(old: list[dict], new: list[dict], days: int = 10, limit: int = 400) -> list[dict]:
    seen = {}
    for it in old + new:
        key = hashlib.sha1(it["u"].encode()).hexdigest()[:12]
        if key in seen:
            seen[key]["p"] = sorted(set(seen[key].get("p", [])) | set(it.get("p", [])))
            continue
        it = dict(it, id=key)
        seen[key] = it
    cutoff = iso(now() - dt.timedelta(days=days))
    out = [it for it in seen.values() if (it.get("d") or "") >= cutoff and (it.get("p") or it.get("tm"))]
    out.sort(key=lambda it: it.get("d") or "", reverse=True)
    for it in out:
        it.pop("x", None)
    return out[:limit]
