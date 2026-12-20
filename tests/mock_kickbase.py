"""Fake-Kickbase-Server für Tests des Abruf-Skripts. Die Antwortformen folgen der Community-Doku
(https://github.com/kevinskyba/kickbase-api-doc). Alle Namen und Zahlen sind Testdaten.

Einzeln starten: python3 tests/mock_kickbase.py 8765
In Tests: server, port = start()  ->  KICKBASE_BASE=http://127.0.0.1:<port>
Login: max@example.com / pw. Liga 222 ("Unsere 12er Liga") hat einen Transfermarkt, Liga 111 nicht.
"""
import json
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TEAMS = [("2", "Bayern"), ("3", "Dortmund"), ("7", "Leverkusen")]
PROFILES = {
    "2": [
        {"i": "1685", "n": "Kimmich", "st": 8, "pos": 3, "mv": 57136532, "mvt": 2, "ap": 181, "tid": "2", "sdmvt": -1580000},
        {"i": "4001", "n": "Pavlović", "st": 0, "pos": 3, "mv": 31200000, "mvt": 2, "ap": 176, "tid": "2", "sdmvt": -420000},
        {"i": "383", "n": "Ulreich", "st": 0, "pos": 1, "mv": 500000, "mvt": 0, "tid": "2", "sdmvt": 0},
    ],
    "3": [
        {"i": "5001", "n": "Veerman", "st": 2, "pos": 3, "mv": 14300000, "mvt": 1, "ap": 118, "tid": "3", "sdmvt": 310000},
        {"i": "5002", "n": "Kobel", "st": 0, "pos": 1, "mv": 18900000, "mvt": 1, "ap": 133, "tid": "3", "sdmvt": 120000},
    ],
    "7": [
        {"i": "6001", "n": "Schick", "st": 0, "pos": 4, "mv": 35415535, "mvt": 1, "ap": 172, "tid": "7", "sdmvt": 58382},
        {"i": "6002", "n": "Maza", "st": 1, "pos": 3, "mv": 9800000, "mvt": 2, "ap": 121, "tid": "7", "sdmvt": -150000},
        {"i": "6003", "n": "García", "st": 0, "pos": 3, "mv": 22100000, "mvt": 1, "ap": 160, "tid": "7", "sdmvt": 90000},
    ],
}
FIRST = {"1685": "Joshua", "4001": "Aleksandar", "5001": "Joey", "5002": "Gregor", "6001": "Patrik", "6002": "Ibrahim", "6003": "Aleix"}
TP = {"1685": (1950, 10), "4001": (1938, 11), "5001": (1416, 12), "5002": (1595, 12), "6001": (2069, 12), "6002": (968, 8), "6003": (1918, 12)}
STXT = {"1685": "Rote Karte", "5001": "Muskuläre Probleme", "6002": "Sprunggelenksverletzung"}
POINTS = {"2": [("4001", 150)], "3": [("5001", 210), ("5002", 88)], "7": [("6001", 260), ("6003", 140)]}
MARKET = [
    {"i": "6003", "fn": "Aleix", "n": "García", "tid": "7", "pos": 3, "st": 0, "mv": 22150000, "mvt": 1, "p": 1918, "ap": 160, "exs": 93600, "prc": 22150000},
    {"i": "5002", "fn": "Gregor", "n": "Kobel", "tid": "3", "pos": 1, "st": 0, "mv": 18900000, "mvt": 1, "p": 1595, "ap": 133, "exs": 20000, "prc": 21000000, "u": {"i": "77", "n": "Manager X"}},
    {"i": "9999", "fn": "Neu", "n": "Zugang", "tid": "2", "pos": 2, "st": 0, "mv": 1200000, "mvt": 0, "p": 0, "ap": 0, "exs": 50000, "prc": 1200000},
]


class H(BaseHTTPRequestHandler):
    calls: list[str] = []  # alle Anfragen (Methode und Pfad), damit Tests die Zahl der Zugriffe prüfen können

    def log_message(self, *a):
        pass

    def send(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def authed(self):
        return self.headers.get("Authorization") == "Bearer tok123"

    def do_POST(self):
        H.calls.append("POST " + self.path)
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        if self.path == "/v4/user/login":
            if body.get("em") == "max@example.com" and body.get("pass") == "pw":
                return self.send({"u": {"id": "9"}, "srvl": [{"id": "111", "name": "Andere Liga", "cpi": "1"},
                                                            {"id": "222", "name": "Unsere 12er Liga", "cpi": "1"}], "tkn": "tok123"})
            return self.send({"err": 1}, 401)
        self.send({}, 404)

    def do_GET(self):
        H.calls.append("GET " + self.path)
        if not self.authed():
            return self.send({}, 401)
        p = self.path
        if p == "/v4/competitions/1/table":
            return self.send({"it": [{"tid": t, "tn": n} for t, n in TEAMS]})
        m = re.match(r"/v4/competitions/1/teams/(\w+)/teamprofile$", p)
        if m:
            return self.send({"tid": m[1], "it": PROFILES.get(m[1], [])})
        m = re.match(r"/v4/competitions/1/players/(\w+)$", p)
        if m:
            pid = m[1]
            prof = next((x for t in PROFILES.values() for x in t if x["i"] == pid), None)
            if not prof:
                return self.send({}, 404)
            tp, g = TP.get(pid, (0, 0))
            return self.send({"i": pid, "fn": FIRST.get(pid, ""), "ln": prof["n"], "st": prof["st"], "stxt": STXT.get(pid),
                              "tp": tp, "ap": prof.get("ap", 0), "smc": g, "mv": prof["mv"]})
        m = re.match(r"/v4/competitions/1/teams/(\w+)/teamcenter\?dayNumber=(\d+)$", p)
        if m:
            return self.send({"tid": m[1], "it": [{"i": i, "n": "x", "p": v, "mdst": 5} for i, v in POINTS.get(m[1], [])]})
        m = re.match(r"/v4/leagues/(\w+)/market$", p)
        if m:
            return self.send({"it": MARKET if m[1] == "222" else []})
        self.send({}, 404)


def start(port: int = 0):
    """Startet den Server im Hintergrund und gibt (server, port) zurück."""
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 8765), H).serve_forever()
