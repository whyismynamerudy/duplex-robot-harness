"""Local policy regressions. No SSH, simulator, credentials or model."""
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parent / '.mac/rua'
sys.path.insert(0, str(ROOT))
from PIL import Image
from rua import Policy
from rua.serve import parsed_profile
from offline_timing import TimingBackend


class Recovery(unittest.TestCase):
    def exercise(self, script, *, grace=1.0, forecast=False, reject=False):
        profile = parsed_profile(json.loads((ROOT/'examples/direct.json').read_text()))
        backend = TimingBackend()
        backend.script = script
        backend.reply_drain_seconds = grace
        images = {cam: Image.new('RGB', (320, 240)) for cam in profile.cameras}
        with tempfile.TemporaryDirectory() as folder:
            with Policy(profile, backend, output=folder, lookahead=True) as policy:
                policy.reset('Offline connection check')
                active = None
                for seq in range(400):
                    if policy.stop_event.is_set():
                        break
                    policy.submit(seq, images)
                    action = policy.poll()
                    if action:
                        self.assertTrue(forecast and action.name == 'move_z')
                        active = action.id
                        self.assertTrue(policy.predict_next(active, '10 mm up'))
                    if active and reject and backend.attempt == 2:
                        policy.feedback(active, 'failed', 'target below table')
                        active = None
                    if active and not policy.valid(active):
                        policy.feedback(active, 'cancelled')
                        break
                    time.sleep(.04)
                else:
                    self.fail('Policy failed to stop')
            events = (Path(folder)/policy.run_id/'events.jsonl').read_text()
            rows = [json.loads(line) for line in events.splitlines()]
            self.assertFalse([e for e in rows if e['event'] == 'error'])
            return rows

    def test_failed_forecast(self):
        rows = self.exercise([(200, {'action':'move_z','mm':10}),
                              (400, {'action':'move_z','mm':40}),
                              (200, {'action':'move_z','mm':10}),
                              (300, {'action':'cancel'})], forecast=True, reject=True)
        self.assertEqual([e['mm'] for e in rows if e['event']=='decision'], [10,10])
        self.assertTrue(any(e.get('reason')=='invalidated forecast' for e in rows))
        self.assertFalse(any(e['event']=='reconnect' for e in rows))

    def test_stock_expiration(self):
        rows = self.exercise([(1900, {'action':'left'})]*3, grace=0)
        self.assertEqual([e['why'] for e in rows if e['event']=='limit'], ['connection'])
        self.assertFalse(any(e['event'] in ('dispatch','drained') for e in rows))

    def test_silent_peer(self):
        rows = self.exercise([(None, {'action':'left'})]*3)
        self.assertEqual([e['why'] for e in rows if e['event']=='limit'], ['connection'])
        self.assertEqual(sum(e['event']=='connected' for e in rows), 3)
        self.assertFalse(any(e['event']=='dispatch' for e in rows))

    def test_repeated_late(self):
        rows = self.exercise([(1900, {'action':'left'})]*4)
        self.assertEqual([e['why'] for e in rows if e['event']=='limit'], ['stale clicks'])
        self.assertEqual(sum(e['event']=='drained' for e in rows), 4)
        self.assertFalse(any(e['event'] in ('dispatch','reconnect') for e in rows))

    def test_late_cancel_revokes_forecast_motion(self):
        rows = self.exercise([(200, {'action':'move_z','mm':10}),
                              (1900, {'action':'cancel'})], forecast=True)
        self.assertEqual([e['reason'] for e in rows if e['event']=='cancel'], ['model cancel'])
        self.assertTrue(any(e['event']=='drained' for e in rows))
        self.assertEqual(sum(e['event']=='dispatch' for e in rows), 1)


if __name__ == '__main__':
    unittest.main()
