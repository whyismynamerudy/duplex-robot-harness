import unittest
from unittest.mock import patch

import numpy as np
from scipy.spatial.transform import Rotation

from adapter.center import CenterTrack, geometric_center
from score_center import compare
from test_rgbd import camera


class CenterTest(unittest.TestCase):
    def test_support_plane_and_outliers(self):
        grid = np.array([[x,y,.825] for x in (-.02,.02) for y in (-.04,.04)]*20)
        points = np.vstack([grid,[1,2,3]])
        np.testing.assert_allclose(geometric_center(points,.765),[0,0,.795])
        self.assertIsNone(geometric_center(points[:3],.765))

    def test_stationary_center_under_rotation_and_lift(self):
        track = CenterTrack(0,camera(),(50,50))
        pivot = np.array([.025,0,.79])
        cloud = np.array([[x,y,.815] for x in (0,.05) for y in (-.02,.02)]*10)
        rot = Rotation.from_euler('y',35,degrees=True).as_matrix()
        track.method = 'mock'
        for tick,rise in enumerate((0,.02),1):
            shift = pivot-rot@pivot+[0,0,rise]
            with patch.object(track.model,'points',return_value=cloud), \
                 patch.object(track,'register',return_value=(.002,rot,shift)):
                row = track.update(tick,{'head':camera()})
            self.assertEqual(row['lift_mm'],rise*1000)
            self.assertNotEqual(row['anchor_lift_mm'],row['lift_mm'])

    def test_missing_pose_and_occlusion(self):
        track = CenterTrack(0,camera(),(50,50))
        with patch.object(track,'register',return_value=None):
            row = track.update(1,{'head':camera(.815)})
        self.assertEqual(row['lift_source'],'depth')
        self.assertEqual(row['lift_mm'],40)
        self.assertIsNone(row['center_mm'])
        row = track.update(2,{})
        self.assertIsNone(row['lift_mm'])
        self.assertEqual(row['lift_source'],'unknown')

    def test_scoring_requires_unchanged_inputs(self):
        prior = [dict(tick=1,lift_mm=12)]
        rows = [dict(tick=1,depth_lift_mm=12,lift_mm=10,center_mm=[0,0,10],anchor_mm=[0,0,15],anchor_lift_mm=15)]
        args = (rows,prior,{'0':[0,0,0],'1':[0,0,.01]},dict(step=1,frame=0))
        self.assertEqual(compare(*args)['mae_mm'],dict(depth=2,anchor=5,center=0))
        prior[0]['lift_mm'] = 13
        with self.assertRaises(ValueError):
            compare(*args)
