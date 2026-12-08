"""Run:  python -m unittest discover tests"""
import csv
import io
import os
import sys
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path
from unittest import mock

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
sys.path.insert(0, str(ROOT))
TEMP = tempfile.mkdtemp()
os.environ["DSS_DB"] = str(Path(TEMP) / "test.sqlite")

import agent
import app
import db
import llm
import loader
import tools
from tools import ToolError

for variable in ("GROQ_API_KEY", "GEMINI_API_KEY", "LLM_PROVIDER"):
    os.environ.pop(variable, None)          # tests never call a real service


def fixtures():
    data = {}
    for file in sorted(FIXTURES.glob("*.csv")):
        data.update(loader.load(file.name, file.read_bytes()))
    return data


def ask(question, **kw):
    return agent.answer(question, fixtures(), mode="offline", **kw)


def first(question, **kw):
    reply = ask(question, **kw)
    return reply["results"][0]


def rows(name):
    with open(FIXTURES / f"{name}.csv", newline="") as f:
        return list(csv.DictReader(f))


def means(name, key, value):
    """Independent calculation without pandas."""
    groups = defaultdict(list)
    for r in rows(name):
        groups[r[key]].append(float(r[value]))
    return {k: sum(v) / len(v) for k, v in groups.items()}


class SixExampleQuestions(unittest.TestCase):
    def ask(self, q):
        return first(q)

    def check_means(self, result, expected):
        got = {r[0]: float(r[1].replace(",", "")) for r in result["table"]["rows"]}
        self.assertEqual(set(got), set(expected))
        for key in expected:
            self.assertAlmostEqual(got[key], expected[key], delta=0.006)

    def test_microcontroller_performance(self):
        r = self.ask("Analyze the performance of different microcontrollers")
        self.assertEqual((r["dataset"], r["tool"]), ("microcontrollers", "performance"))
        scores = means("microcontrollers", "microcontroller", "benchmark_score")
        self.assertIn(f"Best benchmark_score: {max(scores, key=scores.get)}", r["explanation"])

    def test_iot_power(self):
        for word in ("IoT", "loT"):
            r = self.ask(f"Compare the power consumption of these {word} devices")
            self.check_means(r, means("iot_devices", "device", "power_consumption_mw"))

    def test_failure_rates(self):
        r = self.ask("Identify the sensors with the highest failure rates")
        failed, tested = defaultdict(int), defaultdict(int)
        for row in rows("sensor_failures"):
            failed[row["sensor"]] += int(row["failures"])
            tested[row["sensor"]] += int(row["units_tested"])
        worst = max(failed, key=lambda s: failed[s] / tested[s])
        self.assertEqual(r["table"]["rows"][0][0], worst)
        self.assertAlmostEqual(float(r["table"]["rows"][0][-1]), failed[worst] / tested[worst] * 100, delta=0.006)

    def test_temperature_graph(self):
        r = self.ask("Generate a graph showing temperature variations")
        self.assertEqual(r["tool"], "trend")
        self.assertTrue(r["chart"].startswith("data:image/png"))

    def test_maintenance(self):
        df = fixtures()["lab_equipment"][0]
        r = tools.maintenance(df, "equipment_name", "status", "last_maintenance_date",
                              "maintenance_interval_days", today="2026-12-05")
        self.assertEqual({x[0] for x in r["table"]["rows"]},
                         {"Oscilloscope 2", "Function Generator", "DC Power Supply",
                          "Soldering Station", "Digital Multimeter"})
        self.assertEqual(self.ask("Find the laboratory equipment that requires maintenance")["tool"], "maintenance")
        self.assertGreater(len(self.ask("Is any faulty equipment needing repair?")["table"]["rows"]), 1)

    def test_response_time(self):
        r = self.ask("Calculate the average response time of each embedded system")
        self.check_means(r, means("embedded_systems", "system", "response_time_ms"))


class NewFeatures(unittest.TestCase):
    def test_two_steps(self):
        reply = ask("Find the sensor that fails most and compare its failures by lab")
        self.assertEqual(len(reply["results"]), 2)
        self.assertEqual(reply["plan"][1]["filters"], {"sensor": ["Gas"]})
        self.assertEqual({r[0] for r in reply["results"][1]["table"]["rows"]}, {"Lab 1", "Lab 2"})

    def test_follow_up(self):
        one = ask("Identify the sensors with the highest failure rates")
        two = ask("now show only Lab 2", previous=one["plan"])
        self.assertEqual(two["plan"][0]["filters"], {"lab": ["Lab 2"]})
        three = ask("top 3", previous=two["plan"])
        self.assertEqual(len(three["results"][0]["table"]["rows"]), 3)

    def test_anomaly_is_found(self):
        df = pd.DataFrame({"v": [10, 11, 10, 9, 10, 11, 10, 90, 10, 9]})
        self.assertEqual([row[1] for row in tools.anomalies(df, "v")["table"]["rows"]], ["90"])

    def test_clarifying_choices(self):
        with self.assertRaises(ToolError) as caught:
            ask("average of the iot devices")
        choices = {o["metric"] for o in caught.exception.options}
        self.assertIn("voltage_v", choices)
        result = first("average of the iot devices", chosen="iot_devices", metric="voltage_v")
        self.assertIn("voltage_v", result["explanation"])

    def test_arabic(self):
        self.assertEqual(first("احسب متوسط زمن الاستجابة لكل نظام مدمج")["dataset"], "embedded_systems")
        self.assertEqual(first("ما هي معدات المختبر التي تحتاج صيانة")["tool"], "maintenance")

    def test_translation_with_changed_numbers_is_rejected(self):
        results = [{"explanation": "Highest 16.8%", "recommendations": [], "notes": []}]
        with mock.patch.object(llm, "chat", return_value={"t": ["الأعلى 18.6%"]}):
            agent.to_arabic(results)
        self.assertEqual(results[0]["explanation"], "Highest 16.8%")

    def test_ai_planner_with_simulated_reply(self):
        reply = {"steps": [{"tool": "aggregate", "dataset": "iot_devices",
                            "args": {"group_by": "device", "metric": "voltage_v"}}]}
        with mock.patch.dict(os.environ, {"GROQ_API_KEY": "x"}), mock.patch.object(llm, "chat", return_value=reply):
            out = agent.answer("voltage?", fixtures())
        self.assertIn("groq", out["planner"])

    def test_invented_column_falls_back_to_offline(self):
        bad = {"steps": [{"tool": "aggregate", "dataset": "iot_devices", "args": {"group_by": "device", "metric": "price"}}]}
        with mock.patch.dict(os.environ, {"GROQ_API_KEY": "x"}), mock.patch.object(llm, "chat", return_value=bad):
            out = agent.answer("Compare the power consumption of these IoT devices", fixtures())
        self.assertEqual(out["planner"], "offline rules")
        self.assertTrue(out["warning"])

    def test_real_datasets_load(self):
        app.load_samples()
        self.assertEqual(len(app.SAMPLES["microcontrollers"][0]), 16)
        self.assertEqual(set(app.SAMPLES["temperature_log"][0]["location"]), {"Industrial machine", "Office"})

    def test_unix_time(self):
        frame, _ = loader.load("t.csv", b"ts,temp\n1594512094.3,22\n1594512100.1,23\n")["t"]
        self.assertEqual(frame["ts"].dt.year.iloc[0], 2020)


class FilesAndSafety(unittest.TestCase):
    def setUp(self):
        db.path().unlink(missing_ok=True)
        app.load_samples()
        app.HISTORY.clear()
        db.create_user("teacher", "password123", "instructor")
        self.teacher, self.sara, self.omar = (app.app.test_client() for _ in range(3))
        self.teacher.post("/api/login", json={"username": "teacher", "password": "password123"})
        for client, name in ((self.sara, "sara"), (self.omar, "omar")):
            client.post("/api/register", json={"username": name, "password": "password123", "role": "instructor"})

    def upload(self, client, name, data, shared="0"):
        return client.post("/api/upload", data={"file": (io.BytesIO(data), name), "shared": shared},
                           content_type="multipart/form-data")

    def names(self, client):
        return {d["name"] for d in client.get("/api/me").get_json()["datasets"]}

    def test_sign_in_is_required(self):
        guest = app.app.test_client()
        self.assertEqual(guest.get("/api/me").status_code, 401)
        self.assertEqual(guest.post("/api/ask", json={"question": "x"}).status_code, 401)
        self.assertEqual(guest.post("/api/login", json={"username": "sara", "password": "wrong"}).status_code, 401)

    def test_roles_and_privacy(self):
        self.assertEqual(self.sara.get("/api/me").get_json()["user"]["role"], "student")
        self.upload(self.sara, "mine.csv", b"a,b\nx,1\n", shared="1")      # students cannot share
        self.assertNotIn("mine (sara)", self.names(self.omar))
        self.assertIn("mine (sara)", self.names(self.teacher))
        self.upload(self.teacher, "class.csv", b"a,b\nx,1\n", shared="1")
        listing = self.omar.get("/api/me").get_json()["datasets"]
        shared = next(d for d in listing if d["name"] == "class (teacher)")
        self.assertEqual(self.omar.delete(f"/api/upload/{shared['upload_id']}").status_code, 403)
        self.assertEqual(self.teacher.delete(f"/api/upload/{shared['upload_id']}").status_code, 200)

    def test_passwords_are_hashed(self):
        self.assertNotIn(b"password123", db.path().read_bytes())

    def test_excel_upload_with_own_columns(self):
        buf = io.BytesIO()
        pd.DataFrame({"Board": ["A", "A", "B"], "Supply Current": ["10 mA", "20 mA", "40 mA"]}).to_excel(buf, index=False)
        self.assertEqual(self.upload(self.sara, "boards.xlsx", buf.getvalue()).status_code, 200)
        r = self.sara.post("/api/ask", json={"question": "average supply current of each board", "dataset": "boards"})
        self.assertEqual([row[:2] for row in r.get_json()["results"][0]["table"]["rows"]], [["B", "40"], ["A", "15"]])

    def test_semicolon_and_messy_values(self):
        frame, notes = loader.load("x.csv", b"device;power\na;1,200\nb;5\nc;n/a\nd;7\ne;8\nf;oops\ng;9\n")["x"]
        self.assertEqual(frame["power"].sum(), 1229)
        self.assertTrue(notes)

    def test_mixed_units_are_not_merged(self):
        frame, _ = loader.load("x.csv", b"d,i\na,5 mA\nb,2 A\n")["x"]
        self.assertFalse(pd.api.types.is_numeric_dtype(frame["i"]))

    def test_refuses_instead_of_guessing(self):
        for q in ("Compare the price of these IoT devices", "average cost of sensors", "hello there"):
            with self.assertRaises(ToolError, msg=q):
                ask(q)

    def test_named_items_filter(self):
        r = first("Compare power consumption of MCU-A and MCU-B")
        self.assertEqual({x[0] for x in r["table"]["rows"]}, {"MCU-A", "MCU-B"})

    def test_bad_requests(self):
        self.assertEqual(self.upload(self.sara, "x.exe", b"abc").status_code, 400)
        self.assertEqual(self.upload(self.sara, "x.csv", b"").status_code, 400)
        self.assertEqual(self.sara.post("/api/ask", json={}).status_code, 400)


class NewFeaturesAdded(unittest.TestCase):
    def test_baseline_aggregate(self):
        r = first("Calculate the average response time of each embedded system")
        self.assertIn("baseline", r)
        b = r["baseline"]
        self.assertIn("Compared within embedded_systems", b["label"])
        self.assertIn("not a general rule", b["label"])
        self.assertTrue(any(row["relation"] == "reference" for row in b["rows"]))

    def test_baseline_pick_reference(self):
        r = first("Calculate the average response time of each embedded system", baseline="Weather Station")
        self.assertEqual(r["baseline"]["reference"], "Weather Station")

    def test_why_line(self):
        r = first("Calculate the average response time of each embedded system")
        self.assertIn("why", r)
        self.assertIn("may be related to", r["why"])
        self.assertIn("not proof of cause", r["why"])

    def test_data_quality_report(self):
        report = loader.quality_report(pd.DataFrame({"power_mw":[1,None,1,-1], "b":["x","x","x","x"]}))
        self.assertEqual(report["duplicate_rows"], 1)
        cols = {c["name"]:c for c in report["columns"]}
        self.assertEqual(cols["power_mw"]["missing"], 1)
        self.assertTrue(cols["b"]["constant"])
        self.assertEqual(cols["power_mw"]["impossible"], 1)

    def test_cleaned_copy(self):
        df = pd.DataFrame({"power_mw":[10,-5,10,None], "x":[1,2,1,3]})
        out, log = loader.apply_cleaning(df, {"drop_duplicates":True,"drop_impossible":True,"fill_missing":"median"})
        # -5 is impossible, (10,1) duplicate of first row, missing filled
        self.assertFalse((out["power_mw"] < 0).any())
        self.assertFalse(out["power_mw"].isna().any())
        self.assertTrue(any("impossible" in s.lower() for s in log))

    def test_chart_type_whitelist(self):
        with self.assertRaises(ToolError):
            tools.aggregate(fixtures()["iot_devices"][0], "device", "power_consumption_mw", chart_type="pie")

    def test_battery_life_estimate(self):
        r = ask("which iot device lasts longest on a 2000 mAh battery at 5V?")
        x = r["results"][0]
        self.assertEqual(x["tool"], "battery_life")
        self.assertIn("capacity_mAh", x["formula"])
        self.assertTrue(any("2,000 mAh" in a for a in x["assumptions"]))
        self.assertIn("Estimate only", x["estimate_note"])

    def test_compare_two_files(self):
        a, b = fixtures()["embedded_systems"][0], fixtures()["embedded_systems"][0]
        out = tools.compare_datasets(a, b, "system", ["response_time_ms"], "A", "B")
        self.assertEqual(len(out["table"]["rows"]), 4)
        self.assertTrue(all(r[4] == "0" for r in out["table"]["rows"]))

    def test_saved_question_permissions(self):
        import db
        teacher = app.app.test_client()
        teacher.post("/api/login", json={"username":"teacher","password":"password123"})
        r = teacher.post("/api/saved", json={"title":"T","question":"Average temperature per location","dataset":"temperature_log"})
        self.assertEqual(r.status_code, 200)
        student = app.app.test_client()
        student.post("/api/register", json={"username":"studentx","password":"password123"})
        self.assertEqual(student.post("/api/saved", json={"title":"X","question":"x"}).status_code, 403)
        self.assertGreaterEqual(len(teacher.get("/api/saved").get_json()["questions"]), 1)


if __name__ == "__main__":
    unittest.main()

