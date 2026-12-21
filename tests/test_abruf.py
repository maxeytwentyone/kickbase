"""Testet den täglichen Abruf ohne Netz: Fake-Kickbase (mock_kickbase.py) und nachgebaute Seiten von
OpenLigaDB, kicker und LigaInsider (fake_sources.py). Prüft außerdem die Sperre, die echte
Kickbase-Abfragen außerhalb von GitHub Actions verhindert.

Start: python3 tests/test_abruf.py    oder    python3 -m pytest tests -q
"""
from __future__ import annotations

import contextlib
import importlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "scripts"), str(HERE)]

import fake_sources  # noqa: E402
import mock_kickbase  # noqa: E402
import sources  # noqa: E402


@contextlib.contextmanager
def fetch_module(**env):
    """Importiert fetch_kickbase frisch mit genau dieser Umgebung (das Skript liest sie beim Import)
    und ersetzt alle Abrufe außer Kickbase durch die nachgebauten Seiten."""
    saved_env = dict(os.environ)
    saved = (sources.get, sources.time.sleep)
    for k in list(os.environ):
        if k.startswith(("KICKBASE_", "MODE", "GITHUB_ACTIONS")):
            del os.environ[k]
    os.environ.update(env)
    sources.get = fake_sources.fake_get
    sources.time.sleep = lambda s: None
    sys.modules.pop("fetch_kickbase", None)
    try:
        yield importlib.import_module("fetch_kickbase")
    finally:
        sources.get, sources.time.sleep = saved
        os.environ.clear()
        os.environ.update(saved_env)
        sys.modules.pop("fetch_kickbase", None)


def read(tmp: str, name: str) -> dict:
    return json.loads(pathlib.Path(tmp, name).read_text("utf-8"))


def test_ganzer_lauf():
    srv, port = mock_kickbase.start()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(KICKBASE_BASE=f"http://127.0.0.1:{port}", KICKBASE_EMAIL="max@example.com", KICKBASE_PASSWORD="pw",
                       KICKBASE_LEAGUE="12er", KICKBASE_OUT=f"{tmp}/players.json", KICKBASE_DELAY="0", MODE="both")
            mock_kickbase.H.calls.clear()
            with fetch_module(**env) as fk:
                fk.main()
            first = list(mock_kickbase.H.calls)

            data = read(tmp, "players.json")
            by = {p["id"]: p for p in data["players"]}
            assert len(by) == 9, "8 Spieler von den Vereinsseiten + 1 nur auf dem Markt"
            assert [m["id"] for m in data["market"]] == ["6003", "5002", "9999"], "Liga über KICKBASE_LEAGUE gewählt"
            assert data["market"][0]["kb"] is True and data["market"][1]["kb"] is False
            assert "Manager X" not in json.dumps(data), "Managernamen werden nicht gespeichert"
            assert by["1685"]["n"] == "Joshua Kimmich" and by["1685"]["g"] == 10, "Profil nachgeladen"
            assert by["4001"]["ls"] == 1, "LigaInsider: voraussichtliche Startelf"
            assert by["1685"]["ls"] == -1 and "Sperre" in by["1685"]["lr"], "LigaInsider: fehlt mit Grund"
            assert by["6001"]["ls"] is None, "Seite ohne erkannte Aufstellung: keine Aussage"
            assert by["6001"]["f"] == [260] and data["fmd"] == [13], "Form aus dem Teamcenter"
            assert read(tmp, "fixtures.json")["last_md"] == 13
            news = read(tmp, "news.json")["items"]
            assert any("6001" in n["p"] for n in news if n["s"] == "kicker"), "kicker-Meldung Schick zugeordnet"
            assert any("1685" in n["p"] for n in news if n["s"] == "LigaInsider"), "Vereins-News Kimmich zugeordnet"
            assert len(read(tmp, "history.json")["dates"]) == 1

            # Zweiter Lauf am selben Tag: Form und Profile werden nicht noch einmal geladen
            mock_kickbase.H.calls.clear()
            with fetch_module(**env) as fk:
                fk.main()
            second = list(mock_kickbase.H.calls)
            assert len(read(tmp, "history.json")["dates"]) == 1
    finally:
        srv.shutdown()
    assert sum("teamcenter" in c for c in first) == 3
    assert not any("teamcenter" in c for c in second)
    assert len(second) < len(first), (len(first), len(second))


def kb_env(tmp: str, port: int, **extra) -> dict:
    return dict(KICKBASE_BASE=f"http://127.0.0.1:{port}", KICKBASE_EMAIL="max@example.com", KICKBASE_PASSWORD="pw",
                KICKBASE_LEAGUE="12er", KICKBASE_OUT=f"{tmp}/players.json", KICKBASE_DELAY="0", **extra)


def test_aufstellung_bleibt_nach_dem_spiel():
    """Nach dem Spiel zeigt LigaInsider bis zur nächsten Prognose keine Aufstellung. Die zuletzt erkannte gilt
    weiter (mit ihrem Datum), Ausfälle kommen immer von der aktuellen Seite."""
    srv, port = mock_kickbase.start()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            env = kb_env(tmp, port, MODE="both")
            with fetch_module(**env) as fk:
                fk.main()
                today = fk.berlin_date()
            data = read(tmp, "players.json")
            assert data["li"] == {"2": {"d": today, "s": ["4001"]}}, data["li"]
            # Aufstellung als die vom Freitag markieren, dann Seite ohne Aufstellung (Bayern hat gespielt)
            data["li"]["2"]["d"] = "2026-12-18"
            pathlib.Path(tmp, "players.json").write_text(json.dumps(data), "utf-8")
            fake_sources.BAYERN = fake_sources.LI_BAYERN_NACH_SPIEL
            with fetch_module(**env) as fk:
                fk.main()
            data = read(tmp, "players.json")
            by = {p["id"]: p for p in data["players"]}
            assert data["li"]["2"] == {"d": "2026-12-18", "s": ["4001"]}, "letzte Aufstellung behalten"
            assert by["4001"]["ls"] == 1, "Pavlović bleibt in der Startelf"
            assert by["1685"]["ls"] == -1 and "Sperre" in by["1685"]["lr"], "Ausfall von der aktuellen Seite"
            assert by["383"]["ls"] == 0 and by["383"]["lr"] == "", "Ulreich wieder fit, aber nicht in der Startelf"
            assert by["6001"]["ls"] is None and "7" not in data["li"], "Leverkusen hatte nie eine Aufstellung"
            # Neue Prognose erscheint: wieder aktuell
            fake_sources.BAYERN = fake_sources.LI_BAYERN
            with fetch_module(**env) as fk:
                fk.main()
            assert read(tmp, "players.json")["li"]["2"]["d"] == today
    finally:
        fake_sources.BAYERN = fake_sources.LI_BAYERN
        srv.shutdown()


def test_aufstellung_aus_alten_daten():
    """Umstellung: Die alte players.json hat noch kein li. Die Startelf kommt dann aus den alten ls-Werten
    oder, wenn dort keine steht, aus der git-Historie der Daten."""
    with tempfile.TemporaryDirectory() as tmp:
        run = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *a],
                                        cwd=tmp, check=True, capture_output=True)
        run("init", "-q")
        (pathlib.Path(tmp) / "data").mkdir()
        team = lambda tid, ls, n=11: [{"id": f"{tid}{i:02d}", "t": tid, "ls": ls} for i in range(n)]
        old = {"updated": "2026-12-18T11:53:33Z", "players": team("3", 1) + team("4", 1, 8)}
        pathlib.Path(tmp, "data/players.json").write_text(json.dumps(old), "utf-8")
        run("add", "data")
        run("commit", "-q", "-m", "Daten 18.12.")
        prev = {"updated": "2026-12-20T11:30:16Z", "players": team("2", 1) + team("3", None) + team("4", None)}
        pathlib.Path(tmp, "data/players.json").write_text(json.dumps(prev), "utf-8")
        run("commit", "-q", "-am", "Daten 20.12.")
        players = [dict(p) for p in prev["players"]]
        cwd = os.getcwd()
        os.chdir(tmp)
        try:
            with fetch_module(KICKBASE_OUT="data/players.json") as fk:
                li = fk.apply_lineups(players, {"2": "Bayern", "3": "Dortmund", "4": "Leverkusen"}, {},
                                      {"fetched": {"2", "3", "4"}, "lineup": {}}, prev)
        finally:
            os.chdir(cwd)
    assert li["2"]["d"] == "2026-12-20" and len(li["2"]["s"]) == 11, "aus den ls-Werten der letzten Daten"
    assert li["3"]["d"] == "2026-12-18" and len(li["3"]["s"]) == 11, "aus der git-Historie"
    assert "4" not in li, "8 Spieler sind keine erkannte Aufstellung"
    by = {p["id"]: p for p in players}
    assert by["200"]["ls"] == 1 and by["300"]["ls"] == 1 and by["400"]["ls"] is None


def test_tageslauf_nur_einmal():
    """Externer Wecker und GitHub-Zeitplan lösen beide aus: Kickbase wird trotzdem nur einmal am Tag abgefragt."""
    srv, port = mock_kickbase.start()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            env = kb_env(tmp, port, MODE="daily")
            mock_kickbase.H.calls.clear()
            with fetch_module(**env) as fk:
                fk.main()
            assert mock_kickbase.H.calls, "erster Tageslauf fragt ab"
            before = pathlib.Path(tmp, "players.json").read_text("utf-8")
            mock_kickbase.H.calls.clear()
            with fetch_module(**env) as fk:
                fk.main()
            assert mock_kickbase.H.calls == [], "zweiter Tageslauf am selben Tag: keine Anfrage an Kickbase"
            assert pathlib.Path(tmp, "players.json").read_text("utf-8") == before
            # Start von Hand (both) fragt weiterhin ab
            with fetch_module(**dict(env, MODE="both")) as fk:
                fk.main()
            assert mock_kickbase.H.calls
    finally:
        srv.shutdown()


def test_profile_auch_fuer_billige():
    """Profile: abwechselnd Stammkandidaten (Schnitt ab 40) und eingesetzte Spieler darunter, bei denen zuerst
    die voraussichtliche Startelf und wer zuletzt gespielt hat. Nie eingesetzte (Schnitt 0) und Spieler
    mit Profil, die seitdem nicht gespielt haben, kommen nicht dran."""
    P = lambda i, **x: {"id": i, "st": 0, "mv": 500_000, "ap": 0, "g": None, **x}
    players = [P("a1", ap=120, mv=8_000_000), P("a2", ap=90, mv=40_000_000), P("a3", ap=60, mv=3_000_000),
               P("b1", ap=12), P("b2", ap=25, ls=1), P("b3", ap=30, f=[20]), P("b4", ap=-5, mv=2_000_000),
               P("n1"), P("n2", ap=15, st=128),
               P("d1", ap=100, g=10, dts="2099-01-01", apd=100)]
    with fetch_module() as fk:
        order = [p["id"] for p in fk.details_queue(players, 6)]
        rest = [p["id"] for p in fk.details_queue(players, 50)]
    assert order == ["a1", "b2", "a3", "b3", "a2", "b1"], order
    assert rest == ["a1", "b2", "a3", "b3", "a2", "b1", "b4"], rest


def test_sperre_ohne_github_actions():
    """Gegen das echte Kickbase darf das Skript nur in GitHub Actions laufen. Geprüft wird, dass es vorher abbricht."""
    def no_network(*a, **k):
        raise AssertionError("Es wurde trotz Sperre eine Anfrage geschickt")

    real = urllib.request.urlopen
    urllib.request.urlopen = no_network
    try:
        for base in (None, "https://api.kickbase.com/", "HTTPS://API.Kickbase.com"):
            env = dict(KICKBASE_EMAIL="jemand@example.com", KICKBASE_PASSWORD="x")
            if base:
                env["KICKBASE_BASE"] = base
            with fetch_module(**env) as fk:
                try:
                    fk.main()
                except SystemExit as e:
                    assert "nur aus der GitHub Action" in str(e.code), e.code
                else:
                    raise AssertionError("Skript ist nicht abgebrochen")
                try:
                    fk.Kickbase()
                except SystemExit:
                    pass
                else:
                    raise AssertionError("Kickbase-Client ohne Sperre erzeugt")
    finally:
        urllib.request.urlopen = real


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
