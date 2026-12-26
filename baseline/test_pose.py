import unittest
import numpy as np
from scipy.spatial.transform import Rotation

from adapter.pose import rigid_fit, align, PoseTrack
from score_pose import evaluate
from test_rgbd import camera


class PoseTest(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(23)
        self.source = rng.uniform(-1,1,(250,3))*[.04,.02,.01]+[.25,-.1,.8]
        self.r = Rotation.from_euler('xyz',[6,2,4],degrees=True).as_matrix()
        self.pivot = np.array([.25,-.1,.78])
        self.t = self.pivot - self.r @ self.pivot
        self.target = self.source @ self.r.T + self.t

    def test_tip_without_lift(self):
        r,t = rigid_fit(self.source,self.target)
        np.testing.assert_allclose(r,self.r,atol=1e-9)
        np.testing.assert_allclose(r @ self.pivot+t,self.pivot,atol=1e-9)
        self.assertGreater(np.max(abs(self.target[:,2]-self.source[:,2])),.002)

    def test_registration_without_correspondences(self):
        target = self.target[::-1]+[0,0,.016]
        residual,r,t = align(self.source,target,np.eye(3),np.zeros(3))
        self.assertLess(residual,.001)
        self.assertAlmostEqual((r @ self.pivot+t)[2]-self.pivot[2],.016,places=3)
        self.assertGreater(np.linalg.det(r),.999)

    def test_missing_and_collinear(self):
        points = np.arange(60).reshape(20,3)
        with self.assertRaises(ValueError):
            rigid_fit(points,points)
        self.assertIsNone(align(points,points[:2],np.eye(3),np.zeros(3)))
        track = PoseTrack(0,camera(),(50,50))
        self.assertIsNone(track.update(1,{})['pose'])

    def test_evaluation_uses_world_rotation_and_paired_ticks(self):
        initial = Rotation.from_euler('y',70,degrees=True)
        change = Rotation.from_euler('x',25,degrees=True)
        q = {str(i): np.roll(r.as_quat(),1) for i,r in enumerate([initial,change*initial,initial])}
        rows = [dict(tick=1,lift_mm=20,pose=dict(lift_mm=10,relative_xyzw=change.as_quat())),
                dict(tick=2,lift_mm=90,pose=None)]
        result = evaluate(rows,{'0':[0,0,.8],'1':[0,0,.81],'2':[0,0,.8]},q,0)
        self.assertEqual(result['angle_mae_deg'],0)
        self.assertEqual(result['surface_mae_mm'],10)
        self.assertEqual(result['pose_mae_mm'],0)
        self.assertEqual(result['pose_ticks'],1)
        self.assertEqual(result['rotated_ticks'],1)
