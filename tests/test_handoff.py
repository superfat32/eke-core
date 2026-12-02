import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from eke_core.packing import expand
from eke_core.handoff import prepare
from eke_core.retrieval import PageIndex
from eke_core.request_reuse import request_scope, source_pages


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.index = PageIndex()
        self.addCleanup(self.index.close)
        self.text = "Recorder nominal input is 12 V."
        self.source = self.index.put_document("Example recorder", [self.text])
        self.other = self.index.put_document("Example sensor", ["Sensor nominal input is 5 V."])

    def ask(self, sources, **options):
        return prepare(self.index, "Nominal input?", {"Q1":"recorder nominal input"},
                       sources=sources, **options)

    def test_scope_before_limit(self):
        self.assertFalse(self.ask([])["packet"]["evidence"])
        result = self.ask([self.source])
        self.assertEqual([c["text"] for c in result["packet"]["evidence"]], [self.text])
        self.assertEqual(result["route"]["mode"], "S")

    def test_live_state_is_explicit_in_model_messages(self):
        result = self.ask([self.source], live=True)
        self.assertEqual(json.loads(result["messages"][1]["content"])["evidence_status"], "requires_live_data")
        self.assertIn("Current state is unknown", result["messages"][0]["content"])

    def test_revision_and_idempotence(self):
        self.assertEqual(self.index.put_document("Example recorder", [self.text]), self.source)
        revised = self.index.put_document("Example recorder", ["Recorder nominal input is 10 V."])
        self.assertNotEqual(self.source, revised)
        self.assertEqual(self.ask([self.source])["packet"]["evidence"][0]["text"], self.text)

    def test_packing_is_reversible(self):
        shared = "Shared operating conditions for this synthetic recorder.\n" * 30
        source = self.index.put_document("Simulated recorder", [shared + str(i) for i in range(6)])
        result = self.ask([source])
        packed = json.loads(result["messages"][1]["content"])
        self.assertNotEqual(packed, result["packet"])
        self.assertEqual(expand(packed), result["packet"])

    def test_compiled_fact_needs_exact_source_position(self):
        rid = self.ask([self.source])["packet"]["evidence"][0]["record_id"]
        with tempfile.TemporaryDirectory() as root:
            dbpath = Path(root)/"facts.sqlite"
            db = sqlite3.connect(dbpath)
            db.executescript("PRAGMA user_version=1; CREATE TABLE fact(id,source,data); CREATE TABLE evidence(fact,record);")
            for fid, start in (("valid",0),("stale",1)):
                fact = dict(parameter="nominal input", section="recorder", value="12 V", import_note="example import memo", spans=[
                    dict(record_id=rid, quote=self.text, start=start, end=start+len(self.text))])
                db.execute("INSERT INTO fact VALUES(?,?,?)",(fid,self.source,json.dumps(fact)))
                db.execute("INSERT INTO evidence VALUES(?,?)",(fid,rid))
            db.commit()
            db.close()
            r = self.ask([self.source], fact_db=dbpath)
            self.assertEqual(r["trace"][0]["detail"]["by_topic"]["Q1"], ["valid"])
            self.assertEqual(r["packet"]["engineering_fact_navigation"]["Q1"][0]["value"], "12 V")
            self.assertNotIn("example import memo", r["messages"][1]["content"])

    def test_request_memo_does_not_share_mutations_or_permissions(self):
        calls = []
        def search(project, identifiers, queries, *, source_hashes):
            calls.append(source_hashes)
            return ["example"]
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/"snapshot"
            path.touch()
            with request_scope(path):
                source_pages(search,root,[],["input"],[self.source]).clear()
                self.assertEqual(source_pages(search,root,[],["input"],[self.source]), ["example"])
                source_pages(search,root,[],["input"],[self.other])
            self.assertEqual(len(calls), 2)
