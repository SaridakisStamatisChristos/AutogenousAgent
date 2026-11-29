"""Independent output-cap, quota-type, migration and request regression tests."""
import json
import sqlite3
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from autogenesis.fleet import FleetSettings, GeminiFleetRouter, ModelProfile, estimated_input_tokens
from autogenesis.limits import PUBLISHED_OUTPUT_LIMITS, assert_output_limit
from autogenesis.inference import GeminiBrain, pacific_day
from autogenesis.store import Store

CONFIG=Path(__file__).parents[1]/'config/models.example.json'
NOW=1_800_000_000.0

class OutputAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'state.sqlite3'
        self.store=Store(self.path)
        self.store.fleet_initialize()
        self.addCleanup(self.store.close)
        self.config=FleetSettings.load(CONFIG)

    def router(self, settings=None):
        with patch.dict('os.environ',{'GEMINI_API_KEY':'test-secret'}):
            return GeminiFleetRouter(self.store,replace(settings or self.config,free_tier_confirmed=True),now=lambda:NOW)

    def test_exact_nine_published_token_capacities(self):
        self.assertEqual(len(PUBLISHED_OUTPUT_LIMITS),9)
        self.assertEqual({m.id:m.max_output_tokens for m in self.config.models}, PUBLISHED_OUTPUT_LIMITS)
        for key,limit in PUBLISHED_OUTPUT_LIMITS.items():
            assert_output_limit(key,limit)
            with self.assertRaises(ValueError):assert_output_limit(key,limit+1)

    def test_deep_research_may_use_full_output_ceiling(self):
        r=self.router()
        plan={row['model']:row for row in r.plan('deep_research',prompt='Short question',now=NOW)}
        self.assertEqual(plan['gemini-3.8-flash']['requested_output_tokens'],65536)
        self.assertEqual(plan['gemini-3.1-flash-lite']['requested_output_tokens'],65536)
        self.assertEqual(plan['gemma-4-31b-it']['requested_output_tokens'],32768)
        self.assertEqual(plan['gemma-4-26b-a4b-it']['requested_output_tokens'],32768)

    def test_coding_budget_uses_task_cap_and_model_cap(self):
        r=self.router()
        self.assertTrue(all(item['requested_output_tokens']==32768 for item in r.plan('coding','small')))
        self.assertTrue(all(item['requested_output_tokens']==4096 for item in r.plan('ideation','small')))

    def test_gemma_low_input_tpm_does_not_block_32k_output(self):
        gemma=next(m for m in self.config.models if m.id=='gemma-4-31b-it')
        s=replace(self.config,models=(gemma,))
        r=self.router(s)
        row=r.plan('deep_research',prompt='tiny')[0]
        self.assertEqual(row['requested_output_tokens'],32768)
        self.assertLess(row['estimated_input_tokens'],gemma.tpm)
        claim,why=self.store.fleet_reserve(s,gemma,now=NOW,input_tokens=150,output_tokens=32768)
        self.assertIsNotNone(claim,why)
        usage=self.store.fleet_usage(s.project,gemma.id,NOW,pacific_day(NOW))
        self.assertEqual(usage['minute_input_tokens'],150)
        self.assertEqual(usage['minute_output_tokens'],32768)
        self.assertLess(usage['minute_input_tokens'],gemma.tpm)

    def test_input_quota_enforced_only_against_input_reservations(self):
        m=ModelProfile('quota-fixture',rpm=15,tpm=500,rpd=20,quality=2,max_output_tokens=65536)
        s=replace(self.config,models=(m,),safety_fraction=1,project_tpm=1000)
        self.store.fleet_reserve(s,m,now=NOW,input_tokens=400,output_tokens=32768)
        self.assertEqual(self.store.fleet_reserve(s,m,now=NOW+1,input_tokens=101,output_tokens=256)[1],'model_tpm')
        self.assertIsNotNone(self.store.fleet_reserve(s,m,now=NOW+2,input_tokens=100,output_tokens=256)[0])

    def test_shared_output_budget_reduces_requested_size(self):
        m=ModelProfile('output-fixture',rpm=15,tpm=50000,rpd=20,quality=2,max_output_tokens=65536)
        s=replace(self.config,models=(m,),safety_fraction=1,project_output_tpm=10000)
        r=self.router(s)
        self.assertEqual(r.plan('deep_research','hi')[0]['requested_output_tokens'],10000)
        self.store.fleet_reserve(s,m,now=NOW,input_tokens=500,output_tokens=7000)
        self.assertEqual(r.plan('deep_research','hi')[0]['requested_output_tokens'],3000)
        self.store.fleet_reserve(s,m,now=NOW+1,input_tokens=500,output_tokens=2900)
        self.assertEqual(r.plan('deep_research','hi',now=NOW+2)[0]['requested_output_tokens'],0)

    def test_large_prompt_excluded_even_with_large_output_ceiling(self):
        m=ModelProfile('input-fixture',rpm=10,tpm=600,rpd=20,quality=2,max_output_tokens=65536)
        s=replace(self.config,models=(m,),safety_fraction=1)
        self.assertEqual(self.router(s).plan('deep_research','a'*1500)[0]['requested_output_tokens'],0)

    def test_gemini_request_body_can_use_full_65536(self):
        seen=[]
        def transport(request,timeout):
            seen.append((json.loads(request.data),timeout))
            return {'candidates':[{'content':{'parts':[{'text':json.dumps({'family':'prime_gaps','parameters':{'limit':131},'hypothesis':'Example'})}]}}]}
        model=GeminiBrain('gemini-3.8-flash','test',max_output_tokens=65536,transport=transport)
        self.assertEqual(model.propose([])['family'],'prime_gaps')
        self.assertEqual(seen[0][0]['generationConfig']['maxOutputTokens'],65536)
        self.assertNotIn('temperature',seen[0][0]['generationConfig'])
        self.assertGreater(seen[0][1],18)
        with self.assertRaises(ValueError):GeminiBrain('gemma-4-31b-it','test',max_output_tokens=65536)

    def test_old_fleet_ledger_migrates_conservatively(self):
        with tempfile.TemporaryDirectory() as t:
            path=Path(t)/'legacy.sqlite3'
            db=sqlite3.connect(path)
            db.execute('''CREATE TABLE fleet_requests (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  project TEXT NOT NULL, model TEXT NOT NULL, created_epoch REAL NOT NULL,
                  pacific_day TEXT NOT NULL, reserved_tokens INTEGER NOT NULL,
                  state TEXT NOT NULL DEFAULT 'reserved', error_class TEXT NOT NULL DEFAULT '',
                  http_status INTEGER NOT NULL DEFAULT 0)''')
            db.execute('INSERT INTO fleet_requests(project,model,created_epoch,pacific_day,reserved_tokens) VALUES(?,?,?,?,?)',
                       ('my-google-ai-studio-project','gemma-4-31b-it',NOW,pacific_day(NOW),9000))
            db.commit();db.close()
            reopened=Store(path)
            try:
                reopened.fleet_initialize()
                used=reopened.fleet_usage('my-google-ai-studio-project','gemma-4-31b-it',NOW,pacific_day(NOW))
                self.assertEqual(used['minute_input_tokens'],9000)
                self.assertEqual(used['minute_output_tokens'],0)
                reopened.fleet_initialize()
                self.assertEqual(reopened.fleet_usage('my-google-ai-studio-project',None,NOW,pacific_day(NOW))['day_requests'],1)
            finally:reopened.close()

    def test_project_input_and_output_budget_are_independent(self):
        m=ModelProfile('project-fixture',rpm=30,tpm=100000,rpd=100,quality=2,max_output_tokens=65536)
        s=replace(self.config,models=(m,),safety_fraction=1,project_tpm=600,project_output_tpm=3000)
        self.assertIsNotNone(self.store.fleet_reserve(s,m,now=NOW,input_tokens=100,output_tokens=2500)[0])
        self.assertEqual(self.store.fleet_reserve(s,m,now=NOW+1,input_tokens=100,output_tokens=501)[1],'local_output_tpm')
        self.assertEqual(self.store.fleet_reserve(s,m,now=NOW+2,input_tokens=501,output_tokens=1)[1],'project_tpm')

if __name__=='__main__':unittest.main()
