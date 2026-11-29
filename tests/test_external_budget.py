import tempfile
import unittest
from pathlib import Path
from autogenesis.store import Store

class ExternalBudgetTests(unittest.TestCase):
    def test_day_and_minute_reservations_survive_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'state.sqlite3'
            initial=Store(path)
            try:
                self.assertEqual(initial.reserve_external_lookup('openalex',1800000000,day_limit=2,minute_limit=1),(True,'reserved'))
                self.assertEqual(initial.reserve_external_lookup('openalex',1800000001,day_limit=2,minute_limit=1),(False,'minute_quota'))
            finally: initial.close()
            after=Store(path)
            try:
                self.assertEqual(after.reserve_external_lookup('openalex',1800000061,day_limit=2,minute_limit=1),(True,'reserved'))
                self.assertEqual(after.reserve_external_lookup('openalex',1800000122,day_limit=2,minute_limit=1),(False,'daily_quota'))
                self.assertTrue(after.audit()[0])
            finally:after.close()

if __name__=='__main__':unittest.main()
