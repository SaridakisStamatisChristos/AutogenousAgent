"""No external calls: test model metadata discovery and guarded JSON synchronization."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from autogenesis.fleet import FleetSettings, ModelProfile
from autogenesis.metadata import check_model_limits, sync_model_limits

CONFIG = Path(__file__).parents[1] / 'config/models.example.json'


class MetadataTests(unittest.TestCase):
    def setUp(self):
        self.settings = FleetSettings.load(CONFIG)

    def test_all_nine_configured_models_match_published_limits(self):
        self.assertEqual(len(self.settings.models), 9)
        for model in self.settings.models:
            expected = 32768 if model.id.startswith('gemma-') else 65536
            with self.subTest(model=model.id):
                self.assertEqual(model.max_output_tokens, expected)

    def test_metadata_probe_reads_each_model_and_never_generates(self):
        calls = []
        def fake_transport(request, timeout):
            calls.append((request.method, request.full_url))
            model = request.full_url.split('/')[-1]
            return {
                'name': 'models/' + model,
                'outputTokenLimit': 32768 if model.startswith('gemma-') else 65536,
                'supportedGenerationMethods': ['generateContent', 'countTokens'],
            }
        results = check_model_limits(self.settings, api_key='test-only', transport=fake_transport)
        self.assertEqual(len(results), 9)
        self.assertTrue(all(item['status'] == 'ok' for item in results))
        self.assertTrue(all(m == 'GET' and ':generateContent' not in u for m, u in calls))
        self.assertEqual(len(set(u for _,u in calls)), 9)

    def test_missing_and_inconsistent_metadata_is_rejected(self):
        def mismatched(_request, _timeout):
            return {'name': 'models/wrong', 'outputTokenLimit': 65536,
                    'supportedGenerationMethods': ['generateContent']}
        results = check_model_limits(self.settings, api_key='test-only', transport=mismatched)
        self.assertTrue(all(item['status'] != 'ok' for item in results))
        with tempfile.TemporaryDirectory() as td:
            source = Path(td) / 'models.json'
            source.write_bytes(CONFIG.read_bytes())
            before = source.read_bytes()
            with self.assertRaises(ValueError):
                sync_model_limits(source, results)
            self.assertEqual(source.read_bytes(), before)
            self.assertFalse(source.with_name('models.json.bak').exists())

    def test_sync_changes_only_ceiling_values_and_creates_backup(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / 'models.json'
            original = json.loads(CONFIG.read_text())
            for m in original['models']:
                m['max_output_tokens'] = 1024
            target.write_text(json.dumps(original))
            checked = [{
                'model': m['id'],
                'configured_output_limit': 1024,
                'provider_output_limit': 32768 if m['id'].startswith('gemma-') else 65536,
                'status': 'ok'} for m in original['models']]
            original_bytes = target.read_bytes()
            backup = sync_model_limits(target, checked)
            self.assertEqual(backup.read_bytes(), original_bytes)
            updated = json.loads(target.read_text())
            for a, b in zip(updated['models'], original['models']):
                self.assertEqual({k:v for k,v in a.items() if k!='max_output_tokens'},
                                 {k:v for k,v in b.items() if k!='max_output_tokens'})
            self.assertEqual(updated['task_output_tokens'], original['task_output_tokens'])
            self.assertEqual(updated['project_tpm'],original['project_tpm'])
            FleetSettings.load(target)

    def test_sync_clamps_to_runtime_family_limit(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / 'models.json'
            target.write_bytes(CONFIG.read_bytes())
            checked = [{
                'model': m.id,
                'configured_output_limit': m.max_output_tokens,
                'provider_output_limit': 250000,
                'status': 'ok'} for m in self.settings.models]
            sync_model_limits(target, checked)
            updated = FleetSettings.load(target)
            self.assertEqual([m.max_output_tokens for m in updated.models],
                             [m.max_output_tokens for m in self.settings.models])

    def test_live_probe_key_is_required_but_free_tier_switch_is_not_changed(self):
        with patch.dict('os.environ', {}, clear=True):
            with self.assertRaises(ValueError):
                check_model_limits(self.settings)
        self.assertFalse(self.settings.free_tier_confirmed)


if __name__ == '__main__':
    unittest.main()
