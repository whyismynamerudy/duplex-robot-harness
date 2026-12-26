import json
from types import SimpleNamespace
import unittest
from adapter.landmark import Landmark
from test_rgbd import camera


class LandmarkTest(unittest.TestCase):
    def observe(self,m,tick,z):
        view = camera(z)
        cam = SimpleNamespace(pose=view.pose,fx=100,fy=100,cx=50,cy=50)
        m.observe(tick,{'head':view.rgb},{'cam_head':{'depth':view.depth}},{'head':cam})

    def test_uses_click_frame_and_excludes_lift(self):
        m = Landmark()
        self.observe(m,1,.775)
        self.observe(m,2,.805)
        m.mark(1,[50,50])
        self.assertAlmostEqual(m.track.origin[2],.775)
        self.observe(m,3,.805)
        self.assertIn('moved',m.hint())
        self.assertIn('805',m.hint())
        self.assertNotIn('lift',m.hint())
        self.observe(m,4,.765)
        self.assertIn('lost 1 ticks',m.hint())
        self.assertIn('805',m.hint())
        self.assertEqual(m.visible,1)
        json.dumps(m.summary())

    def test_old_frame_does_not_bind_to_latest(self):
        m = Landmark()
        for tick in range(18):
            self.observe(m,tick,.775)
        m.mark(0,[50,50])
        self.assertIsNone(m.track)
        self.assertIn('untracked',m.hint())
        m.mark(17,[50,50])
        self.assertIsNotNone(m.track)
