import json
from pathlib import Path
import tempfile
import unittest

from demo_control import UPDATE
from server import BFSI, DEMO_FILE, Feed, answer


QUESTION = "Which Bengaluru GCCs in banking, financial services and insurance have evidence of hiring data engineers in the past 30 days?"
EMPTY = "Which Chennai GCCs in BFSI have evidence of hiring data engineers in the past 30 days?"


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "fixture.json"
        self.seed = json.loads(DEMO_FILE.read_text(encoding="utf-8"))
        self.write()
        self.feed = Feed(self.path, demo=True, poll=5)
        self.feed.refresh()

    def write(self):
        self.path.write_text(json.dumps(self.seed), encoding="utf-8")

    def ask(self, question=QUESTION):
        return answer(self.feed, self.feed.snapshot(), question=question)

    def test_answer_matches_filters_records_counts_and_chart(self):
        result = self.ask()
        manual = answer(self.feed, self.feed.snapshot(), filters=result["filters"])
        self.assertEqual(result["interpretation"]["status"], "ready")
        self.assertEqual(result["filters"], {"city": "Bengaluru", "sector": BFSI, "role": "Data engineer", "days": 30})
        self.assertEqual(result["summary"], manual["summary"])
        self.assertEqual(result["records"], manual["records"])
        self.assertEqual(result["series"], manual["series"])
        self.assertEqual(result["summary"]["accounts"], 3)
        self.assertEqual(result["summary"]["evidence"], 4)
        self.assertEqual(result["summary"]["missingDates"], 1)
        self.assertEqual(sum(bucket["count"] for bucket in result["series"]), 4)
        self.assertEqual([record["id"] for record in result["records"]], [f"demo-0{i}" for i in (1, 2, 3, 4)])
        self.assertEqual(result["sync"]["clockDate"], "2026-12-03")
        self.assertEqual(result["sync"]["latestRecordAt"], "2026-11-29")

    def test_no_matches_does_not_claim_no_hiring(self):
        result = self.ask(EMPTY)
        self.assertEqual(result["interpretation"]["status"], "empty")
        self.assertIn("does not prove that no hiring occurred", result["interpretation"]["message"])
        self.assertEqual(result["summary"]["accounts"], 0)
        self.assertEqual(result["records"], [])

    def test_ambiguous_or_unsupported_does_not_broaden(self):
        for query in (
            "GCCs in Bengaluru or Chennai hiring data engineers",
            "Bengaluru GCCs in Paris hiring data engineers",
            "Bengaluru GCCs hiring data engineers in the past 30 days with a salary above $130,000",
            "Bengaluru insurance GCCs hiring data engineers",
            "Bengaluru GCCs not hiring cloud engineers",
            "Bengaluru GCCs hiring data engineers over the past year",
            "Bengaluru GCCs hiring data engineers in the past 2 months",
            "Bengaluru GCCs hiring data engineers in the past 0 days",
            "Bengaluru GCCs hiring data engineers in the past 14 days or last 30 days",
            "Bengaluru GCCs hiring data engineers last 7 days or ever",
            "GCCs",
        ):
            with self.subTest(query=query):
                result = self.ask(query)
                self.assertEqual(result["interpretation"]["status"], "clarify")
                self.assertEqual(result["records"], [])

    def test_alias_and_week_conversion(self):
        result = self.ask("Which Bangalore GCCs in BFSI are hiring data engineers in the past 2 weeks?")
        self.assertEqual(result["filters"], {"city": "Bengaluru", "sector": BFSI, "role": "Data engineer", "days": 14})
        self.assertEqual(result["summary"]["evidence"], 2)

    def test_date_window_is_inclusive_and_exact(self):
        for id_, day in (("demo-boundary-first", "2026-11-04"), ("demo-boundary-out", "2026-11-03"), ("demo-boundary-last", "2026-12-03")):
            self.seed["records"].append(dict(UPDATE, id=id_, sourceUrl="/evidence/" + id_, observedOn=day))
        self.write()
        self.feed.refresh()
        ids = {record["id"] for record in self.ask()["records"]}
        self.assertIn("demo-boundary-first", ids)
        self.assertIn("demo-boundary-last", ids)
        self.assertNotIn("demo-boundary-out", ids)

    def test_missing_dates_and_excluded_future(self):
        self.seed["records"].append(dict(UPDATE, observedOn="2026-12-04"))
        self.write()
        self.feed.refresh()
        result = self.ask("Bengaluru GCCs in BFSI hiring data engineers")
        self.assertEqual(result["summary"]["missingDates"], 1)
        self.assertEqual(result["summary"]["futureDates"], 1)
        self.assertEqual(result["summary"]["evidence"], 6)
        self.assertEqual(sum(bucket["count"] for bucket in result["series"]), 5)
        self.assertIn("included but not charted: 1", result["interpretation"]["message"])
        self.assertIsNone(result["records"][-1]["observedOn"])
        dated = self.ask()
        self.assertEqual(dated["summary"]["evidence"], 4)
        self.assertIn("excluded from this date window: 1", dated["interpretation"]["message"])

    def test_invalid_refresh_retains_snapshot_and_recovers(self):
        baseline = self.ask()
        self.seed["records"].append(dict(UPDATE, observedOn="2026-02-30"))
        self.write()
        self.feed.refresh()
        stale = self.ask()
        self.assertEqual(stale["sync"]["status"], "stale")
        self.assertIn("invalid observedOn", stale["sync"]["error"])
        self.assertEqual(stale["sync"]["lastSuccessAt"], baseline["sync"]["lastSuccessAt"])
        self.assertEqual(stale["sync"]["revision"], baseline["sync"]["revision"])
        self.assertGreaterEqual(stale["sync"]["ageSeconds"], 0)
        self.assertEqual(stale["records"], baseline["records"])
        self.seed["records"][-1] = UPDATE
        self.write()
        self.feed.refresh()
        recovered = self.ask()
        self.assertEqual(recovered["sync"]["status"], "ok")
        self.assertEqual(recovered["sync"]["revision"], baseline["sync"]["revision"] + 1)
        self.assertEqual(recovered["sync"]["latestRecordAt"], "2026-12-03")
        self.assertEqual(recovered["summary"]["accounts"], 4)
        self.assertEqual(recovered["summary"]["evidence"], 5)
        self.feed.refresh()
        self.assertEqual(self.ask()["sync"]["revision"], recovered["sync"]["revision"])

    def test_startup_failure_is_not_marked_no_match(self):
        self.path.unlink()
        feed = Feed(self.path, demo=True, poll=5)
        feed.refresh()
        result = answer(feed, feed.snapshot(), question=QUESTION)
        self.assertEqual(result["sync"]["status"], "unavailable")
        self.assertIsNone(result["sync"]["ageSeconds"])
        self.assertEqual(result["interpretation"]["status"], "unavailable")

    def test_configured_source_keeps_external_evidence_links(self):
        record = dict(UPDATE, city="Bangalore", sector="BFSI", role="Data engineering",
                      sourceUrl="https://example.org/hiring/123", sourceName="Permitted example source",
                      observedOn=None)
        self.seed = {"sourceName": "Test permitted source", "records": [record]}
        self.write()
        feed = Feed(self.path, demo=False, poll=5)
        feed.refresh()
        without_window = answer(feed, feed.snapshot(), question="Bengaluru GCCs in BFSI hiring data engineers")
        self.assertEqual(without_window["sync"]["mode"], "connected")
        self.assertEqual(without_window["interpretation"]["status"], "ready")
        self.assertEqual(without_window["records"][0]["sourceUrl"], record["sourceUrl"])
        self.assertEqual(without_window["summary"]["evidence"], 1)
        self.assertEqual(without_window["summary"]["missingDates"], 1)


if __name__ == "__main__":
    unittest.main()
