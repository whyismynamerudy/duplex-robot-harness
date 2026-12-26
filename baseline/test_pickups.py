import unittest

from adapter.capture import Script
from adapter.fusion import equal_blend
from score_pickups import score


class PickupTest(unittest.TestCase):
    def test_equal_retains_margin(self):
        row = dict(depth_lift_mm=105,center_lift_mm=101,lift_mm=104,
                   center_weight=.25,margin_mm=4,above_100=True)
        equal_blend(row)
        self.assertEqual(row['weighted_mm'],104)
        self.assertEqual(row['lift_mm'],103)
        self.assertEqual(row['center_weight'],.5)
        self.assertFalse(row['above_100'])

    def test_depth_only_and_unknown(self):
        row = dict(depth_lift_mm=104,center_lift_mm=None,lift_mm=104,margin_mm=4)
        equal_blend(row)
        self.assertEqual(row['center_weight'],0)
        self.assertTrue(row['above_100'])
        missing = dict(depth_lift_mm=None,center_lift_mm=None,lift_mm=None,above_100=None)
        equal_blend(missing)
        self.assertIsNone(missing['above_100'])

    def test_trailing_hold(self):
        script = Script([],hold_ticks=20)
        for tick in range(20):
            script.submit(tick)
            self.assertIsNone(script.poll())
        script.submit(20)
        self.assertEqual(script.poll().name,'done')

    def test_early_missed_and_unseen(self):
        rows = [dict(tick=i,depth_lift_mm=102,weighted_mm=102,lift_mm=102,above_100=False)
                for i in (1,2)]
        rows.append(dict(tick=3,lift_mm=None))
        stats = score(rows,{'0':[0,0,0],'1':[0,0,.09],'2':[0,0,.11],'3':[0,0,.12]},0)
        self.assertEqual(stats['raw']['false_high'],1)
        self.assertEqual(stats['guarded']['false_high'],0)
        self.assertEqual(stats['guarded']['missed'],1)
        self.assertEqual(stats['unknown_high'],1)
        self.assertEqual(stats['high_ticks'],2)
