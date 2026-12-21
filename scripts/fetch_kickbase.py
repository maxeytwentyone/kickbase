#!/usr/bin/env python3
"""Holt Marktwerte und den Liga-Transfermarkt von Kickbase für die Web-App (leichte Variante).

Läuft in GitHub Actions und braucht nur die Python-Standardbibliothek.

Umgebungsvariablen (als GitHub-Secrets anlegen):
  KICKBASE_EMAIL     Kickbase-Login (E-Mail)
  KICKBASE_PASSWORD  Kickbase-Passwort
  KICKBASE_LEAGUE    optional: Name (oder Teil davon) oder ID der Liga, falls du in mehreren bist
  KICKBASE_DETAILS   optional: höchstens so viele Spielerprofile pro Lauf (Standard 25, 0 = aus)
  MODE               "both"   = alles in einem Lauf (Standard, ein Login):
                                Marktwerte aller Spieler, Transfermarkt, fehlende Spielerprofile
                     "daily"  = Tageslauf um 7 Uhr: wie "both", aber nur, wenn Kickbase heute (deutsche Zeit)
                                noch nicht abgefragt wurde. Sonst endet er vor dem Login. So bleibt es bei einem
                                Abruf pro Tag, auch wenn der externe Wecker und GitHubs Zeitplan beide auslösen.
                     "values" / "market" = nur ein Teil (für manuelle Starts)

Kickbase hat keine offizielle Schnittstelle. Die Endpunkte stammen aus der Community-Doku
https://github.com/kevinskyba/kickbase-api-doc und können sich jederzeit ändern.
Das Skript liest nur: Es bietet nicht, verkauft nichts und ändert nichts in der Liga.
Ins Log schreibt es nur Zahlen, keine Liga- oder Managernamen (Logs öffentlicher Repos sind öffentlich).

Gegen das echte Kickbase läuft es nur in GitHub Actions (geplanter Lauf gegen 7 Uhr oder ein Start von Hand
in GitHub). Überall sonst, etwa lokal oder in einer Claude-Code-Session, bricht es ab, bevor es eine Anfrage
schickt. Zum Testen: python3 tests/test_abruf.py (Fake-Kickbase, kein Netz).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import sources  # Spielplan, News, LigaInsider (ohne Kickbase-Konto)

BASE = os.environ.get("KICKBASE_BASE", "https://api.kickbase.com").rstrip("/")
OUT = pathlib.Path(os.environ.get("KICKBASE_OUT", "data/players.json"))
FORM_FILE = pathlib.Path(os.environ.get("KICKBASE_FORM_FILE", str(OUT.parent / "form.json")))
FIXTURES = OUT.parent / "fixtures.json"
NEWS = OUT.parent / "news.json"
HISTORY = pathlib.Path(os.environ.get("KICKBASE_HISTORY", str(OUT.parent / "history.json")))
MODE = (os.environ.get("MODE") or "both").strip().lower()
FORM = os.environ.get("KICKBASE_FORM", "1") != "0"  # nach jedem Spieltag 18 Vereinsseiten mit Spieltagspunkten
DETAILS_PER_RUN = int(os.environ.get("KICKBASE_DETAILS", "25"))  # höchstens so viele Spielerprofile pro Lauf (Einsätze, Punkte)
DELAY = float(os.environ.get("KICKBASE_DELAY", "1.0"))  # Pause zwischen Abfragen, um Kickbase zu schonen
HEADERS = {
    "Accept": "application/json",
    "Accept-Language": "de-DE,de;q=0.9",
    "Content-Type": "application/json",
    "User-Agent": "kickbase-plan/1.0 (private)",
}


class ApiError(Exception):
    def __init__(self, msg: str, code: int | None = None):
        super().__init__(msg)
        self.code = code


def guard_real_api() -> None:
    """Das echte Kickbase nur aus GitHub Actions abfragen. So bleibt es bei dem einen Zugriff pro Tag mit Max' Konto."""
    host = (urllib.parse.urlparse(BASE).hostname or "").lower()
    if (host == "kickbase.com" or host.endswith(".kickbase.com")) and os.environ.get("GITHUB_ACTIONS") != "true":
        sys.exit("Abbruch: Das echte Kickbase wird nur aus der GitHub Action abgefragt (täglich gegen 7 Uhr). "
                 "Zum Testen KICKBASE_BASE auf den Fake-Server setzen: python3 tests/test_abruf.py")


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def iso(t: dt.datetime) -> str:
    return t.isoformat().replace("+00:00", "Z")


def berlin_date(t: dt.datetime | str | None = None) -> str:
    """Datum in deutscher Zeit (YYYY-MM-DD), für einen Zeitpunkt oder einen ISO-Zeitstempel wie in players.json."""
    if isinstance(t, str):
        t = dt.datetime.fromisoformat(t.replace("Z", "+00:00"))
    t = t or now()
    try:
        from zoneinfo import ZoneInfo
        return t.astimezone(ZoneInfo("Europe/Berlin")).date().isoformat()
    except Exception:  # ohne Zeitzonen-Daten: Winterzeit
        return t.astimezone(dt.timezone(dt.timedelta(hours=1))).date().isoformat()


def fetched_today(updated: str | None) -> bool:
    try:
        return bool(updated) and berlin_date(updated) == berlin_date()
    except ValueError:
        return False


class Kickbase:
    def __init__(self) -> None:
        guard_real_api()
        self.token: str | None = None
        self.calls = 0

    def request(self, method: str, path: str, body: dict | None = None, tries: int = 3) -> dict:
        for attempt in range(tries):
            headers = dict(HEADERS)
            if self.token:
                headers["Authorization"] = f"Bearer {self.token}"
                headers["Cookie"] = f"kkstrauth={self.token};"
            data = json.dumps(body).encode() if body is not None else None
            req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
            self.calls += 1
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    raw = resp.read()
                    return json.loads(raw.decode("utf-8")) if raw else {}
            except urllib.error.HTTPError as e:
                if e.code in (500, 502, 503, 504) and attempt < tries - 1:
                    time.sleep(10 * (attempt + 1))
                    continue
                if e.code == 429:
                    raise ApiError("Kickbase bremst die Abfragen (HTTP 429). Abbruch, nächster Versuch beim nächsten Lauf.", 429) from None
                raise ApiError(f"HTTP {e.code} bei {method} {path.split('?')[0]}", e.code) from None
            except (urllib.error.URLError, TimeoutError) as e:
                if attempt < tries - 1:
                    time.sleep(10 * (attempt + 1))
                    continue
                raise ApiError(f"Kickbase nicht erreichbar ({type(e).__name__})") from None
        raise ApiError("Kickbase antwortet nicht")

    def get(self, path: str) -> dict:
        time.sleep(DELAY)
        return self.request("GET", path)

    def login(self, email: str, password: str) -> dict:
        try:
            res = self.request("POST", "/v4/user/login",
                               {"em": email, "pass": password, "loy": False, "rep": {}, "ext": True}, tries=1)
        except ApiError as e:
            if e.code in (400, 401, 403):
                sys.exit("Login abgelehnt. Prüfe die Secrets KICKBASE_EMAIL und KICKBASE_PASSWORD.")
            raise
        self.token = res.get("tkn")
        if not self.token:
            sys.exit("Login ohne Token. Hat Kickbase die Anmeldung geändert?")
        return res


def pick_league(kb: Kickbase, login: dict) -> tuple[str, str]:
    """Gibt (Liga-ID, Wettbewerbs-ID) zurück."""
    leagues = [(str(it.get("id") or it.get("i") or ""), str(it.get("name") or it.get("n") or ""), str(it.get("cpi") or "1"))
               for it in login.get("srvl") or []]
    if not leagues:
        leagues = [(str(it.get("i") or it.get("id") or ""), str(it.get("n") or it.get("name") or ""), str(it.get("cpi") or "1"))
                   for it in kb.get("/v4/leagues/selection").get("it") or []]
    leagues = [l for l in leagues if l[0]]
    if not leagues:
        sys.exit("Keine Liga gefunden. Bist du mit diesem Konto in einer Kickbase-Liga?")
    wanted = (os.environ.get("KICKBASE_LEAGUE") or "").strip()
    if wanted:
        hit = [l for l in leagues if l[0] == wanted or wanted.casefold() in l[1].casefold()]
        if not hit:
            sys.exit(f"Keine deiner {len(leagues)} Ligen passt zum Secret KICKBASE_LEAGUE.")
        return hit[0][0], hit[0][2]
    if len(leagues) > 1:
        print(f"Hinweis: {len(leagues)} Ligen gefunden, nehme die erste. "
              "Lege das Secret KICKBASE_LEAGUE mit dem Liganamen an, um eine andere zu wählen.")
    return leagues[0][0], leagues[0][2]


def full_name(fn: str | None, ln: str | None) -> str:
    return f"{(fn or '').strip()} {(ln or '').strip()}".strip()


def fetch_values(kb: Kickbase, comp: str, prev: dict[str, dict], known_teams: dict[str, str] | None = None) -> tuple[list[dict], dict[str, str]]:
    """Marktwerte, Trend, Schnitt und Status aller Spieler über die 18 Vereinsseiten."""
    teams = dict(known_teams or {})
    if len(teams) < 18:  # Vereinsliste nur abfragen, wenn sie noch nicht bekannt ist (spart eine Abfrage pro Tag)
        table = kb.get(f"/v4/competitions/{comp}/table").get("it") or []
        teams = {str(t.get("tid")): str(t.get("tn") or "") for t in table if t.get("tid") is not None}
    if not teams:
        raise ApiError("Keine Vereine in der Tabelle gefunden")
    players: dict[str, dict] = {}
    for tid in teams:
        for it in kb.get(f"/v4/competitions/{comp}/teams/{tid}/teamprofile").get("it") or []:
            pid = str(it.get("i") or it.get("pi") or "")
            if not pid:
                continue
            old = prev.get(pid, {})
            ln = str(it.get("n") or old.get("ln") or "")
            st = int(it.get("st") or 0)
            players[pid] = {
                "id": pid,
                "n": old.get("n") if old.get("ln") == ln and old.get("n") else ln,  # voller Name, sobald einmal bekannt
                "ln": ln,
                "t": str(it.get("tid") or tid),
                "pos": int(it.get("pos") or 0),
                "st": st,
                "mv": int(it.get("mv") or 0),
                "d": int(it.get("sdmvt") or 0),
                "mvt": int(it.get("mvt") or 0),
                "ap": int(it.get("ap") or 0),
                "tp": old.get("tp"),
                "g": old.get("g"),
                "sx": old.get("sx", "") if st and st == old.get("st") else "",
                "dts": old.get("dts"),
                "w": old.get("w"),
                "wd": old.get("wd"),
                "apd": old.get("apd"),
                "ls": old.get("ls"), "lr": old.get("lr"), "lu": old.get("lu"), "f": old.get("f"),
            }
    print(f"Marktwerte: {len(teams)} Vereine, {len(players)} Spieler")
    return sorted(players.values(), key=lambda p: -p["mv"]), teams


def apply_details(p: dict, d: dict) -> None:
    """Überträgt die Profildaten (voller Name, Punkte, Einsätze, Verletzungstext) auf einen Spieler."""
    p["n"] = full_name(d.get("fn"), d.get("ln") or p["ln"]) or p["n"]
    if d.get("ln"):
        p["ln"] = str(d["ln"])
    if d.get("tp") is not None:
        p["tp"] = d["tp"]
    if d.get("smc") is not None:
        p["g"] = d["smc"]
    if d.get("st") is not None:
        p["st"] = int(d["st"])
    p["sx"] = str(d.get("stxt") or "") if p["st"] else ""
    p["dts"] = now().date().isoformat()
    p["apd"] = p.get("ap")  # Punkteschnitt zum Zeitpunkt des Profils: ändert er sich, gab es neue Spiele


def needs_details(p: dict) -> bool:
    """Profil fehlt, oder es ist älter als 6 Tage und der Spieler hat seitdem gespielt (Schnitt hat sich geändert).
    In der Winterpause ändert sich nichts, dann wird auch nichts neu geladen."""
    if p.get("g") is None:
        return True
    stale_before = (now() - dt.timedelta(days=6)).date().isoformat()
    return (p.get("dts") or "") < stale_before and p.get("apd") != p.get("ap")


def details_queue(players: list[dict], limit: int) -> list[dict]:
    """Wessen Profil als Nächstes geladen wird, höchstens `limit`. Zwei Gruppen, abwechselnd, damit beide vorankommen:
    Stammkandidaten (Schnitt ab 40): zuerst bezahlbare (bis 30 Mio) ohne Einsatzdaten, nach Punkteschnitt.
    Ergänzungsspieler (unter 40, aber schon eingesetzt, meist die ganz billigen): für ihre Einsatzchance in der App,
    zuerst voraussichtliche Startelf (LigaInsider), dann wer zuletzt gespielt hat, dann bis 1 Mio.
    Sind alle erfasst, wird nur noch nachgeladen, wenn ein Spieler neu gespielt hat."""
    live = [p for p in players if p.get("st") != 128 and needs_details(p)]
    main = sorted((p for p in live if (p.get("ap") or 0) >= 40),
                  key=lambda p: (p.get("mv", 0) > 30_000_000, p.get("g") is not None, -(p.get("ap") or 0)))
    low = sorted((p for p in live if (p.get("ap") or 0) < 40 and (p.get("ap") or 0) != 0),
                 key=lambda p: (p.get("g") is not None, p.get("ls") != 1, not p.get("f"),
                                p.get("mv", 0) > 1_000_000, -(p.get("ap") or 0)))
    todo: list[dict] = []
    while len(todo) < limit and (main or low):
        for q in (main, low):
            if q and len(todo) < limit:
                todo.append(q.pop(0))
    return todo


def fetch_details_backfill(kb: Kickbase, comp: str, players: list[dict], limit: int) -> None:
    """Lädt pro Lauf höchstens `limit` Spielerprofile nach (Reihenfolge: details_queue)."""
    if limit <= 0:
        return
    todo = details_queue(players, limit)
    failed = 0
    for p in todo:
        try:
            apply_details(p, kb.get(f"/v4/competitions/{comp}/players/{p['id']}"))
        except ApiError as e:
            if e.code == 429:
                raise
            failed += 1
    relevant = [p for p in players if (p.get("ap") or 0) != 0 and p.get("st") != 128]
    known = sum(1 for p in relevant if p.get("g") is not None)
    print(f"Profile: {len(todo) - failed} nachgeladen, {known} von {len(relevant)} eingesetzten Spielern erfasst"
          + (f", {failed} fehlgeschlagen" if failed else ""))


def update_history(players: list[dict]) -> None:
    """Speichert einmal pro Tag die Marktwerte (letzte 21 Tage) und trägt den Verlauf der letzten 7 Tage ein."""
    today = now().date().isoformat()
    hist = {"dates": [], "mv": {}}
    if HISTORY.exists():
        try:
            hist = json.loads(HISTORY.read_text("utf-8"))
        except ValueError:
            pass
    dates, mv = list(hist.get("dates") or []), dict(hist.get("mv") or {})
    if dates and dates[-1] == today:
        col = len(dates) - 1
    else:
        dates.append(today)
        col = len(dates) - 1
    for p in players:
        row = list(mv.get(p["id"]) or [])
        row += [None] * (len(dates) - len(row))
        row[col] = p.get("mv")
        mv[p["id"]] = row
    for pid in list(mv):
        mv[pid] = (mv[pid] + [None] * (len(dates) - len(mv[pid])))[:len(dates)]
    if len(dates) > 21:
        cut = len(dates) - 21
        dates = dates[cut:]
        mv = {k: v[cut:] for k, v in mv.items()}
    mv = {k: v for k, v in mv.items() if any(x is not None for x in v)}
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    HISTORY.write_text(json.dumps({"dates": dates, "mv": mv}, separators=(",", ":")), "utf-8")
    # Veränderung über bis zu 7 Tage
    last = len(dates) - 1
    for p in players:
        row = mv.get(p["id"]) or []
        base_i = next((i for i in range(max(0, last - 7), last) if i < len(row) and row[i]), None)
        if base_i is None or not p.get("mv"):
            p["w"], p["wd"] = None, None
            continue
        span = (dt.date.fromisoformat(dates[last]) - dt.date.fromisoformat(dates[base_i])).days
        p["w"], p["wd"] = int(p["mv"] - row[base_i]), span
    print(f"Marktwert-Verlauf: {len(dates)} Tage gespeichert")


def fetch_market(kb: Kickbase, league_id: str, comp: str, players: list[dict]) -> list[dict]:
    """Transfermarkt der Liga plus Details (voller Name, Punkte, Spiele, Verletzungstext) nur für diese Spieler."""
    t = now()
    by_id = {p["id"]: p for p in players}
    market = []
    for it in kb.get(f"/v4/leagues/{league_id}/market").get("it") or []:
        pid = str(it.get("i") or it.get("pi") or "")
        if not pid:
            continue
        exs = it.get("exs")
        market.append({
            "id": pid,
            "prc": int(it.get("prc") or it.get("mv") or 0),
            "exp": iso(t + dt.timedelta(seconds=int(exs))) if isinstance(exs, (int, float)) else None,
            "kb": not it.get("u"),  # ohne Verkäufer = von Kickbase gelistet; Managernamen speichern wir nicht
        })
        p = by_id.get(pid)
        if p is None:
            p = {"id": pid, "n": "", "ln": "", "t": "", "pos": 0, "st": 0, "mv": 0, "d": 0, "mvt": 0,
                 "ap": 0, "tp": None, "g": None, "sx": ""}
            players.append(p)
            by_id[pid] = p
        p["ln"] = str(it.get("n") or p["ln"])
        p["n"] = full_name(it.get("fn"), it.get("n")) or p["n"] or p["ln"]
        p["t"] = str(it.get("tid") or p["t"])
        p["pos"] = int(it.get("pos") or p["pos"])
        p["st"] = int(it.get("st") or 0)
        if it.get("mv"):
            p["mv"] = int(it["mv"])
        if it.get("ap") is not None:
            p["ap"] = int(it["ap"])
        if it.get("p") is not None:
            p["tp"] = it.get("p")
    failed = 0
    for m in market:
        p = by_id[m["id"]]
        if not needs_details(p):
            continue
        try:
            d = kb.get(f"/v4/competitions/{comp}/players/{m['id']}")
        except ApiError as e:
            if e.code == 429:
                raise
            failed += 1
            continue
        apply_details(p, d)
    print(f"Transfermarkt: {len(market)} Spieler" + (f", {failed} Details fehlgeschlagen" if failed else ""))
    return market


def recover_lineups(missing: list[str]) -> dict[str, dict]:
    """Sucht für Vereine ohne bekannte Aufstellung die zuletzt erkannte in den letzten Daten-Commits
    (git-Historie von players.json, die Action holt dafür die letzten 30 Commits). Nötig nur einmal nach der
    Umstellung auf gespeicherte Aufstellungen. Ohne git-Historie, etwa in den Tests, liefert sie nichts."""
    if not missing or OUT.is_absolute():
        return {}
    git = lambda *a: subprocess.run(["git", *a], capture_output=True, text=True, timeout=60, check=True).stdout
    try:
        log = git("log", "-n", "30", "--format=%H %cI", "--", OUT.as_posix())
    except Exception:
        return {}
    found: dict[str, dict] = {}
    for line in log.splitlines():
        sha, when = line.split()
        try:
            old = json.loads(git("show", f"{sha}:./{OUT.as_posix()}"))
        except Exception:
            continue
        for tid in missing:
            starters = sorted(str(p["id"]) for p in old.get("players") or [] if p.get("t") == tid and p.get("ls") == 1)
            if tid not in found and len(starters) >= 9:
                found[tid] = {"d": berlin_date(old.get("updated") or when), "s": starters}
        if len(found) == len(missing):
            break
    return found


def apply_lineups(players: list[dict], teams: dict[str, str], status: dict, info: dict, prev: dict) -> dict:
    """Überträgt die LigaInsider-Angaben auf die Spieler und gibt die Aufstellungen je Verein zurück
    ({Vereins-ID: {"d": Datum, "s": [Kickbase-IDs der Startelf]}}).

    Nach dem Spiel eines Vereins zeigt LigaInsider keine voraussichtliche Aufstellung mehr, bis die Prognose
    für das nächste Spiel erscheint, in der Winterpause also wochenlang. Dann gilt die zuletzt erkannte weiter,
    "d" sagt, von wann sie ist. Wer fehlt und warum, kommt immer von der aktuellen Seite."""
    today = berlin_date()
    lineups = {tid: {"d": today, "s": s} for tid, s in info["lineup"].items()}
    prev_li = prev.get("li") or {}
    by_team: dict[str, list[dict]] = {}
    for p in players:
        by_team.setdefault(p.get("t"), []).append(p)
    missing = []
    for tid in teams:
        if tid in lineups:
            continue
        old = prev_li.get(tid)
        if not old:  # players.json von vor der Umstellung: Startelf steckt nur in den alten ls-Werten
            starters = sorted(p["id"] for p in by_team.get(tid, []) if p.get("ls") == 1)
            old = {"d": berlin_date(prev["updated"]), "s": starters} if len(starters) >= 9 and prev.get("updated") else None
        if old:
            lineups[tid] = old
        else:
            missing.append(tid)
    lineups.update(recover_lineups(missing))
    for p in players:
        if p.get("t") not in info["fetched"]:
            continue  # Seite heute nicht geladen: alte Angaben bleiben stehen
        s = status.get(p["id"])
        lineup = lineups.get(p.get("t"))
        p["lu"] = (s or {}).get("lu") or p.get("lu")
        if s and s.get("ls") == -1:
            p["ls"], p["lr"] = -1, s.get("lr") or ""
        elif lineup and p["id"] in lineup["s"]:
            p["ls"], p["lr"] = 1, ""
        elif lineup and s:
            p["ls"], p["lr"] = 0, ""
        else:
            p["ls"], p["lr"] = None, ""
    kept = [tid for tid in lineups if tid not in info["lineup"]]
    print(f"Aufstellungen: {len(info['lineup'])} aktuell, {len(kept)} vom letzten Spiel behalten, "
          f"{sum(1 for tid in teams if tid not in lineups)} unbekannt")
    return {tid: lineups[tid] for tid in teams if tid in lineups}


def run_external(kb: Kickbase, comp: str, teams: dict[str, str], players: list[dict], prev: dict) -> dict:
    """Spielplan (OpenLigaDB), Form (Kickbase, nur nach einem neuen Spieltag), LigaInsider und kicker-News.
    Fällt eine Quelle aus, bleiben deren alte Daten stehen."""
    out: dict = {"li": prev.get("li") or {}}
    fx = None
    try:
        fx = sources.fetch_openligadb(teams)
        FIXTURES.write_text(json.dumps(fx, ensure_ascii=False, separators=(",", ":")), "utf-8")
    except Exception as e:
        print(f"OpenLigaDB fehlgeschlagen ({type(e).__name__}), alter Spielplan bleibt")
    try:
        out["fmd"] = fetch_form(kb, comp, teams, (fx or {}).get("last_md"), players)["md"]
    except ApiError as e:
        print(f"Form fehlgeschlagen: {e}")
    try:
        status, li_news, li_info = sources.fetch_ligainsider(teams, players)
        out["li"] = apply_lineups(players, teams, status, li_info, prev)
    except Exception as e:  # alte Angaben bleiben stehen
        print(f"LigaInsider fehlgeschlagen ({type(e).__name__})")
        li_news = []
    items = list(li_news)
    try:
        items += sources.fetch_kicker()
    except Exception as e:
        print(f"kicker-RSS fehlgeschlagen ({type(e).__name__})")
    sources.match_news(items, players, teams)
    old = []
    if NEWS.exists():
        try:
            old = json.loads(NEWS.read_text("utf-8")).get("items") or []
        except ValueError:
            old = []
    merged = sources.merge_news(old, items)
    NEWS.write_text(json.dumps({"items": merged}, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"News: {len(merged)} gespeichert, {sum(1 for i in items if i.get('p'))} neue mit Spielerbezug")
    return out


def fetch_form(kb: Kickbase, comp: str, teams: dict[str, str], last_md: int | None, players: list[dict]) -> dict:
    """Spieltagspunkte für die Form: nur wenn seit dem letzten Lauf ein Spieltag abgeschlossen wurde,
    dann einmal 18 Vereinsseiten (teamcenter) für genau diesen Spieltag. Speichert die letzten 6 Spieltage."""
    form = {"md": [], "p": {}}
    if FORM_FILE.exists():
        try:
            form = json.loads(FORM_FILE.read_text("utf-8"))
        except ValueError:
            pass
    mds, pts = list(form.get("md") or []), dict(form.get("p") or {})
    if FORM and last_md and last_md not in mds:
        got: dict[str, int] = {}
        for tid in teams:
            res = kb.get(f"/v4/competitions/{comp}/teams/{tid}/teamcenter?dayNumber={last_md}")
            for it in res.get("it") or []:
                pid = str(it.get("i") or "")
                if pid and it.get("p") is not None:
                    got[pid] = int(it["p"])
        mds.append(last_md)
        for pid in set(pts) | set(got):
            pts[pid] = (list(pts.get(pid) or []) + [None] * len(mds))[:len(mds) - 1] + [got.get(pid)]
        print(f"Form: Spieltag {last_md} geladen, {len(got)} Spieler mit Punkten")
    else:
        print("Form: kein neuer Spieltag")
    if len(mds) > 6:
        cut = len(mds) - 6
        mds, pts = mds[cut:], {k: v[cut:] for k, v in pts.items()}
    pts = {k: v for k, v in pts.items() if any(x is not None for x in v)}
    FORM_FILE.write_text(json.dumps({"md": mds, "p": pts}, separators=(",", ":")), "utf-8")
    for p in players:
        row = pts.get(p["id"])
        p["f"] = row[-5:] if row else None
    return {"md": mds[-5:]}


def main() -> None:
    guard_real_api()
    email = os.environ.get("KICKBASE_EMAIL", "").strip()
    password = os.environ.get("KICKBASE_PASSWORD", "")
    if not email or not password:
        sys.exit("Die Secrets KICKBASE_EMAIL und KICKBASE_PASSWORD fehlen (Settings → Secrets and variables → Actions).")

    prev: dict = {}
    if OUT.exists():
        try:
            prev = json.loads(OUT.read_text("utf-8"))
        except ValueError:
            prev = {}
    prev_players = {p["id"]: p for p in prev.get("players") or [] if isinstance(p, dict) and p.get("id")}

    mode = MODE if MODE in ("values", "market", "both", "daily") else "both"
    if mode == "daily":
        if fetched_today(prev.get("updated")):
            print(f"Tageslauf: Kickbase wurde heute schon abgefragt (Stand {prev.get('updated')}), kein zweiter Abruf.")
            return
        mode = "both"
    if mode == "market" and not prev_players:
        mode = "both"  # beim allerersten Lauf braucht die App die Spielerliste

    kb = Kickbase()
    login = kb.login(email, password)
    league_id, comp = pick_league(kb, login)

    players = list(prev_players.values())
    teams = prev.get("teams") or {}
    market = prev.get("market") or []
    updated, market_updated = prev.get("updated"), prev.get("market_updated")
    try:
        if mode in ("values", "both"):
            players, teams = fetch_values(kb, comp, prev_players, prev.get("teams") or {})
            updated = iso(now())
        if mode in ("market", "both"):
            market = fetch_market(kb, league_id, comp, players)
            market_updated = iso(now())
        if mode in ("values", "both"):
            fetch_details_backfill(kb, comp, players, DETAILS_PER_RUN)
            update_history(players)
    except ApiError as e:
        sys.exit(f"Abbruch: {e}")

    extra = {"fmd": prev.get("fmd") or [], "li": prev.get("li") or {}}
    if mode == "both":
        extra.update(run_external(kb, comp, teams, players, prev))

    data = {
        "v": 1,
        "updated": updated,
        "market_updated": market_updated,
        "teams": teams,
        "players": sorted(players, key=lambda p: -p.get("mv", 0)),
        "market": market,
        "fmd": extra.get("fmd") or [],
        "li": extra.get("li") or {},
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"Gespeichert ({mode}): {len(data['players'])} Spieler, {len(market)} auf dem Markt, {kb.calls} Abfragen")


if __name__ == "__main__":
    main()
