import unittest
from unittest.mock import patch
import numpy as np
from adapter.split import SplitTrack, VerticalShift
from test_rgbd import camera


class SplitTest(unittest.TestCase):
    def test_robust_shift_and_equal_camera_weight(self):
        points = np.zeros((101,3))
        points[:,2] = np.linspace(.77,.79,101)
        tracker = VerticalShift(points)
        wrist = np.tile(points,(50,1))
        wrist[:,2] += .04
        wrist[0,2] = 1.5
        self.assertAlmostEqual(tracker.measure([wrist]),40,delta=.2)
        self.assertAlmostEqual(tracker.measure([points,wrist]),20,delta=.2)
        self.assertIsNone(tracker.measure([]))

    def test_lift_without_rotation(self):
        tracker = SplitTrack(0,camera(),(50,50))
        with patch.object(tracker,'register',return_value=None):
            row = tracker.update(1,{'head':camera(.815)})
        self.assertEqual(row['lift_mm'],40)
        self.assertIsNone(row['rotation_xyzw'])

    def test_bad_registration_cannot_move_height(self):
        tracker = SplitTrack(0,camera(),(50,50))
        tracker.method = "mock"
        bad = (.002,np.eye(3),np.array([0.,0.,.08]))
        with patch.object(tracker,'register',return_value=bad):
            row = tracker.update(1,{'head':camera()})
        self.assertIsNotNone(row['rotation_xyzw'])
        self.assertEqual(row['lift_mm'],0)
        self.assertNotIn('80mm',row['hint'])

    def test_no_stale_estimate(self):
        tracker = SplitTrack(0,camera(),(50,50))
        tracker.update(1,{'head':camera(.815)})
        for tick,views in enumerate([{},dict(head=camera(),right_wrist=camera(.825))],2):
            row = tracker.update(tick,views)
            self.assertIsNone(row['lift_mm'])
            self.assertIsNone(row['rotation_xyzw'])

    def test_scoring_without_orientation_labels(self):
        from score_split import compare
        old = [dict(tick=1,pose=None,lift_mm=12)]
        new = [dict(tick=1,rotation_xyzw=None,lift_mm=10)]
        stats = compare(old,new,{'0':[0,0,0],'1':[0,0,.01]},None,0)
        self.assertEqual(stats['with_surface_fallback']['split_mm'],0)
        self.assertIsNone(stats['with_surface_fallback']['rotated_ticks'])
        new[0]['rotation_xyzw'] = [0,0,0,1]
        with self.assertRaises(ValueError):
            compare(old,new,{'0':[0,0,0],'1':[0,0,.01]},None,0)
