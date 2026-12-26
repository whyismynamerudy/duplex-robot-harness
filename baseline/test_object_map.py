from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from scipy.spatial.transform import Rotation

from adapter.object_map import MapTrack, ObjectMap
from test_rgbd import camera


class MapTest(unittest.TestCase):
    def setUp(self):
        self.origin = np.array([.2,.1,.8])
        self.model = ObjectMap(self.origin,self.origin[None,:],0)
        self.point = self.origin + [.022,.014,.008]

    def add(self,tick):
        r = Rotation.from_euler('z',tick*30,degrees=True).as_matrix()
        t = np.array([.05,.02,.03])
        observed = (r@self.point+t)[None,:]
        self.model.integrate(tick,dict(head=observed,right_wrist=observed),r,t)

    def test_identity_through_motion_and_reload(self):
        self.add(1)
        self.assertEqual(len(self.model.cells),1)
        self.add(2)
        self.assertEqual(len(self.model.cells),2)
        np.testing.assert_allclose(self.model.points()[1],self.point)
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'shape.npz'
            self.model.save(path)
            restored = ObjectMap.load(path)
            np.testing.assert_allclose(restored.points(),self.model.points())
            self.assertEqual(list(restored.cells.values())[1][1:],(2,2,5))
            self.model = restored
            self.add(3)
            self.assertEqual(len(self.model.cells),2)
            self.assertEqual(list(self.model.cells.values())[1][1:],(3,3,5))

    def test_stale_votes_do_not_confirm(self):
        self.add(1)
        self.add(6)
        self.assertEqual(len(self.model.cells),1)
        with self.assertRaises(ValueError):
            self.add(6)

    def test_occlusion_and_conflict_do_not_write(self):
        track = MapTrack(0,camera(),(50,50))
        points = track.model.points()
        for tick,views in enumerate([{},dict(head=camera(),right_wrist=camera(.825))],1):
            self.assertIsNone(track.update(tick,views)['pose'])
        np.testing.assert_array_equal(points,track.model.points())
        self.assertEqual(track.model.tick,0)

    def test_capacity(self):
        self.model.capacity = 1
        self.add(1)
        self.add(2)
        self.assertEqual(len(self.model.cells),1)
