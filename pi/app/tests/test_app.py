import json, sys, tempfile, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "web"))
from airgun.api import App


class AppTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = self.dir.name + "/t.db"
        self.app = App(self.path, dev=True)

    def tearDown(self):
        self.app.db.con.close()
        self.dir.cleanup()

    def call(self, method, url, body=None, status=200):
        s, ctype, out = self.app.handle(method, url, body)
        self.assertEqual(s, status, out)
        return json.loads(out) if "json" in ctype else out

    def test_zero_setup(self):
        v = self.call("POST", "/api/dev/shot", {"x": 3, "y": 4})
        self.assertEqual(v["shots"][0]["distance"], 5)
        self.assertEqual(v["shooters"][0]["name"], "Shooter 1")
        self.assertTrue(v["event"]["name"].startswith("Shooting 20"))

    def test_kept_after_restart(self):
        self.call("POST", "/api/dev/shot")
        self.app.db.con.close()
        self.app = App(self.path, dev=True)
        self.assertEqual(len(self.call("GET", "/api/live")["shots"]), 1)

    def test_stats(self):
        for x in (-3, 3):
            v = self.call("POST", "/api/dev/shot", {"x": x, "y": 4})
        self.assertEqual(v["stats"], {"count": 2, "mean_distance": 5, "mean_x": 0,
                                      "mean_y": 4, "group_size": 6})

    def test_shooters_and_moving_a_shot(self):
        a = self.call("POST", "/api/shooters", {"name": "Anna", "birth_year": "1980"})
        sid = self.call("GET", "/api/live")["session"]["id"]
        self.call("PUT", f"/api/sessions/{sid}/shooters/{a['id']}")
        v = self.call("POST", "/api/dev/shot")
        self.assertEqual(v["shots"][0]["shooter_id"], a["id"])
        self.call("DELETE", f"/api/sessions/{sid}/shooters/{a['id']}", status=400)
        self.call("PATCH", f"/api/shots/{v['shots'][0]['id']}", {"shooter_id": 1})
        v = self.call("DELETE", f"/api/sessions/{sid}/shooters/{a['id']}")
        self.assertEqual(v["session"]["active_shooter_id"], 1)
        self.call("DELETE", f"/api/sessions/{sid}/shooters/1", status=400)

    def test_at_most_eight(self):
        sid = self.call("GET", "/api/live")["session"]["id"]
        for n in range(8):
            p = self.call("POST", "/api/shooters", {"name": f"P{n}"})
            self.call("PUT", f"/api/sessions/{sid}/shooters/{p['id']}",
                      status=200 if n < 7 else 400)

    def test_new_session_after_pause_and_new_event_next_day(self):
        self.call("POST", "/api/dev/shot")
        old = (datetime.now(timezone.utc) - timedelta(minutes=31)).isoformat()
        self.app.db.con.execute("UPDATE shot SET time = ?", (old,))
        v = self.call("POST", "/api/dev/shot")
        self.assertEqual((v["event"]["id"], v["number"], len(v["shots"])), (1, 2, 1))
        self.app.db.con.execute("UPDATE event SET date = '2020-01-01'")
        self.assertEqual(self.call("POST", "/api/dev/shot")["event"]["id"], 2)

    def test_sql_is_read_only(self):
        self.call("POST", "/api/dev/shot")
        self.call("POST", "/api/dev/sql", {"sql": "DELETE FROM shot"}, 400)
        r = self.call("POST", "/api/dev/sql", {"sql": "SELECT COUNT(*) FROM shot"})
        self.assertEqual(r["rows"], [[1]])
        self.call("POST", "/api/dev/shot")  # writing still works

    def test_dev_is_off_on_a_box(self):
        self.app.dev = False
        self.call("POST", "/api/dev/shot", status=404)

    def test_bad_input(self):
        self.call("POST", "/api/shooters", {"name": " "}, 400)
        self.call("PATCH", "/api/sessions/1", {"id": 5}, 400)
        self.call("GET", "/api/live")
        self.call("PATCH", "/api/sessions/1", {"mask_mm": "nan"}, 400)
        self.assertEqual(self.call("PATCH", "/api/sessions/1", {"mask_mm": "40"})
                         ["session"]["mask_mm"], 40)

    def test_csv_and_reset(self):
        self.call("POST", "/api/dev/shot")
        self.assertEqual(len(self.call("GET", "/api/export.csv?session=1").splitlines()), 2)
        self.assertEqual(self.call("GET", "/api/events")[0]["sessions"][0]["shots"], 1)
        self.assertEqual(self.call("POST", "/api/dev/reset")["shots"], [])


if __name__ == "__main__":
    unittest.main()
