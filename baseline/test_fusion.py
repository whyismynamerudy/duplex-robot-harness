import unittest
import numpy as np
from adapter.fusion import FusionTrack, fuse
from score_fusion import compare
from test_rgbd import camera


class FusionTest(unittest.TestCase):
    def test_weights_respond_to_evidence(self):
        stable = np.full((2,5),10.)
        changed = np.array([[0.,5.,10.,15.,20.]]*2)
        def weight(profile,residual=1,support=.9):
            return fuse(10,20,profile,residual,support)['center_weight']
        self.assertGreater(weight(changed),weight(stable))
        self.assertGreater(weight(stable),weight(stable,8))
        self.assertGreater(weight(stable),weight(stable,support=0))
        self.assertGreater(weight(stable[:1]),weight(stable))

    def test_fallback_and_margin(self):
        def depth(value):
            return fuse(value,None,np.full((1,5),value),None,0)
        self.assertEqual(depth(102)['lift_mm'],102)
        self.assertFalse(depth(102)['above_100'])
        self.assertTrue(depth(110)['above_100'])
        stable = np.full((2,5),110.)
        conflict = fuse(110,85,stable,4,.5)
        self.assertGreater(conflict['margin_mm'],fuse(110,110,stable,4,.5)['margin_mm'])
        self.assertFalse(conflict['above_100'])

    def test_no_stale_verdict(self):
        track = FusionTrack(0,camera(),(50,50))
        track.update(1,{'head':camera(.82)})
        row = track.update(2,{})
        for field in ('lift_mm','center_weight','above_100','margin_mm'):
            self.assertIsNone(row[field])

    def test_threshold_tradeoff(self):
        old = [dict(tick=i,depth_lift_mm=102,lift_mm=102,lift_source='depth') for i in (1,2)]
        new = [dict(r,above_100=False,margin_mm=4) for r in old]
        result = compare(new,old,{'0':[0,0,0],'1':[0,0,.095],'2':[0,0,.11]},
                         dict(frame=0,step=1))
        self.assertEqual(result['false_high']['fusion'],1)
        self.assertEqual(result['false_high']['guarded'],0)
        self.assertEqual(result['missed_high']['guarded'],1)
        self.assertEqual(result['false_high']['equal_guarded'],0)
