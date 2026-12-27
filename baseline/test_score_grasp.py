import json
from pathlib import Path
import tempfile
import unittest
from score_grasp import score


class ScoreTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.result = dict(layout=5, passed=True, lift_mm=112, steps=71,
                           reason='environment ended', events=[dict(attempt=1)])
        self.official = dict(eval_time=1, details={'0':dict(layout_id=5,success=True)})

    def evaluate(self,miss=False):
        (self.root/'5.json').write_text(json.dumps(self.result))
        return score(self.root,self.official,miss,clock=True)

    def test_require_independent_verdict(self):
        self.result['passed'] = False
        with self.assertRaises(ValueError):
            self.evaluate()

    def test_initial_success_cannot_count_as_recovery(self):
        with self.assertRaises(ValueError):
            self.evaluate(True)
        self.result['events'].extend([dict(injected='skip first close'),dict(failure='close')])
        with self.assertRaises(ValueError):
            self.evaluate(True)
        self.result['events'].append(dict(attempt=2))
        self.assertEqual(self.evaluate(True)['recovered'],1)

    def test_declined_approach_is_not_injected(self):
        self.official['details']['0']['success'] = False
        self.result.update(passed=False,events=[],reason='no reachable grasp')
        self.assertEqual(self.evaluate(True)['injections'],0)
