import unittest
import numpy as np
from adapter.rgbd import SurfaceTrack, View


def camera(z=.775, offset=0, wrist=False):
    pose = np.eye(4)
    pose[:3,3] = [offset,0,1.]
    if wrist:
        pose[:3,:3] = [[0,1,0],[-1,0,0],[0,0,1]]
    rgb = np.zeros((101,101,3),np.uint8)
    depth = np.zeros((101,101))
    delta = round(offset*100/(1-z))
    x,y = (50,50+delta) if wrist else (50-delta,50)
    rgb[y-5:y+6,x-5:x+6] = [90,180,80]
    depth[y-5:y+6,x-5:x+6] = 1-z
    return View(rgb,depth,pose,[100,100,50,50])


class TrackTest(unittest.TestCase):
    def setUp(self):
        self.m = SurfaceTrack(0,camera(),(50,50))

    def test_camera_motion_is_not_lift(self):
        for i in range(1,5):
            r = self.m.update(i,{'wrist':camera(offset=.01*i,wrist=True)})
            self.assertEqual(r['lift_mm'],0)
            np.testing.assert_allclose(r['xyz_mm'],[0,0,775],atol=2)

    def test_fuse_then_wrist_then_drop(self):
        r = self.m.update(1,{'head':camera(.81),'wrist':camera(.812,.02,True)})
        self.assertEqual(r['state'],'fused')
        self.assertEqual(r['lift_mm'],36)
        self.assertEqual(self.m.update(2,{'wrist':camera(.86)})['lift_mm'],85)
        self.assertEqual(self.m.update(3,{'head':camera()})['lift_mm'],0)
        self.assertEqual(len(self.m.events),3)

    def test_no_stale_lift(self):
        empty = camera()
        empty.depth.fill(np.nan)
        r = self.m.update(1,{'head':empty})
        self.assertIsNone(r['lift_mm'])
        self.assertEqual(r['last_seen'],0)
        self.assertEqual(self.m.update(2,{'head':camera()})['state'],'single')
        self.assertEqual(self.m.update(14,{'head':camera()})['state'],'confirming')
        with self.assertRaises(ValueError):
            self.m.update(12,{})

    def test_conflict(self):
        r = self.m.update(1,{'head':camera(),'wrist':camera(.82)})
        self.assertEqual(r['state'],'conflict')
        self.assertIsNone(r['lift_mm'])
        self.assertEqual(r['xyz_mm'],[0,0,775])

    def test_bad_mark_and_distractors(self):
        with self.assertRaises(ValueError):
            SurfaceTrack(0,camera(),(2,2))
        with self.assertRaises(ValueError):
            SurfaceTrack(0,camera(.765),(50,50))
        other = camera()
        other.rgb[:] = [240,20,20]
        self.assertIsNone(self.m.update(1,{'head':other})['lift_mm'])
        self.assertIsNone(self.m.update(2,{'head':camera(.92)})['lift_mm'])

    def test_tall_neutral_object(self):
        view = camera(.88)
        view.rgb[view.depth>0] = [185,185,185]
        track = SurfaceTrack(0,view,(50,50))
        self.assertAlmostEqual(track.origin[2],.88)
        self.assertEqual(track.update(1,{'head':view})['lift_mm'],0)

    def test_depth_boundary_splits_touching_same_color_objects(self):
        view = camera()
        view.rgb[45:56,56:70] = [90,180,80]
        view.depth[45:56,56:70] = .16
        result = self.m.update(1,{'head':view})
        self.assertEqual(result['lift_mm'],0)
        self.assertEqual(result['xyz_mm'][0],0)

    def test_reacquisition_needs_consecutive_consistent_observations(self):
        for tick in range(1,15):
            self.assertIsNone(self.m.update(tick,{})['lift_mm'])
        for tick,z in [(15,.78),(16,.82)]:
            self.assertIsNone(self.m.update(tick,{'head':camera(z)})['lift_mm'])
        self.assertIsNone(self.m.update(17,{})['lift_mm'])
        self.assertIsNone(self.m.update(18,{'head':camera(.82)})['lift_mm'])
        self.assertEqual(self.m.update(19,{'head':camera(.82)})['lift_mm'],45)

    def test_no_jump_to_distant_matching_segment(self):
        view = camera()
        view.pose[0,3] = .08
        for tick in (1,20,21):
            self.assertIsNone(self.m.update(tick,{'head':view})['lift_mm'])
