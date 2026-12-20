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
