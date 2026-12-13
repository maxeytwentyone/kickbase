#!/usr/bin/env python3
"""Holt Marktwerte und den Liga-Transfermarkt von Kickbase für die Web-App (leichte Variante).

Läuft in GitHub Actions und braucht nur die Python-Standardbibliothek.

Umgebungsvariablen (als GitHub-Secrets anlegen):
  KICKBASE_EMAIL     Kickbase-Login (E-Mail)
  KICKBASE_PASSWORD  Kickbase-Passwort
  KICKBASE_LEAGUE    optional: Name (oder Teil davon) oder ID der Liga, falls du in mehreren bist
  MODE               "values" = Marktwerte aller Spieler (abends, ca. 20 Abfragen)
                     "market" = Transfermarkt + Details der Marktspieler (morgens, ca. 2-12 Abfragen)
                     "both"   = beides (manueller Start)

Kickbase hat keine offizielle Schnittstelle. Die Endpunkte stammen aus der Community-Doku
https://github.com/kevinskyba/kickbase-api-doc und können sich jederzeit ändern.
Das Skript liest nur: Es bietet nicht, verkauft nichts und ändert nichts in der Liga.
Ins Log schreibt es nur Zahlen, keine Liga- oder Managernamen (Logs öffentlicher Repos sind öffentlich).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import sys
import time
import urllib.error
import urllib.request

BASE = os.environ.get("KICKBASE_BASE", "https://api.kickbase.com").rstrip("/")
OUT = pathlib.Path(os.environ.get("KICKBASE_OUT", "data/players.json"))
MODE = (os.environ.get("MODE") or "both").strip().lower()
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


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def iso(t: dt.datetime) -> str:
    return t.isoformat().replace("+00:00", "Z")


class Kickbase:
    def __init__(self) -> None:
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


def fetch_values(kb: Kickbase, comp: str, prev: dict[str, dict]) -> tuple[list[dict], dict[str, str]]:
    """Marktwerte, Trend, Schnitt und Status aller Spieler über die 18 Vereinsseiten."""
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
            }
    print(f"Marktwerte: {len(teams)} Vereine, {len(players)} Spieler")
    return sorted(players.values(), key=lambda p: -p["mv"]), teams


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
        try:
            d = kb.get(f"/v4/competitions/{comp}/players/{m['id']}")
        except ApiError as e:
            if e.code == 429:
                raise
            failed += 1
            continue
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
    print(f"Transfermarkt: {len(market)} Spieler" + (f", {failed} Details fehlgeschlagen" if failed else ""))
    return market


def main() -> None:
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

    mode = MODE if MODE in ("values", "market", "both") else "both"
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
            players, teams = fetch_values(kb, comp, prev_players)
            updated = iso(now())
        if mode in ("market", "both"):
            market = fetch_market(kb, league_id, comp, players)
            market_updated = iso(now())
    except ApiError as e:
        sys.exit(f"Abbruch: {e}")

    data = {
        "v": 1,
        "updated": updated,
        "market_updated": market_updated,
        "teams": teams,
        "players": sorted(players, key=lambda p: -p.get("mv", 0)),
        "market": market,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"Gespeichert ({mode}): {len(data['players'])} Spieler, {len(market)} auf dem Markt, {kb.calls} Abfragen")


if __name__ == "__main__":
    main()
