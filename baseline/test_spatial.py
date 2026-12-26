import unittest

import numpy as np

from adapter.spatial import SpatialMemory


class SpatialTest(unittest.TestCase):
    def setUp(self):
        self.m = SpatialMemory()
        self.im = np.zeros((160,200,3),np.uint8)
        self.im[50:87,50:87] = np.random.default_rng(14).integers(0,256,(37,37,3))
        self.m.observe(0,0,self.im)

    def test_source_frame_recall_and_age(self):
        m = self.m
        shifted = np.roll(self.im,30,axis=1)
        m.observe(1,.1,shifted)
        self.assertTrue(m.mark(0,(68,68),.15))
        m.observe(2,.2,shifted)
        self.assertIsNone(m.current(.2))
        m.observe(3,.3,shifted)
        self.assertEqual(m.origin.xy,(68,68))
        self.assertEqual(m.current(.3).xy,(98,68))
        self.assertIsNone(m.current(.8))
        self.assertIn('lost',m.hint(.8))
        self.assertEqual(m.last.seq,3)

    def test_occlusion_and_ambiguity(self):
        m = self.m
        m.mark(0,(68,68),0)
        for i in (1,2):
            m.observe(i,i/10,self.im)
        self.assertIsNotNone(m.current(.2))
        duplicate = self.im + np.roll(self.im,60,axis=1)
        for i in (3,4):
            m.observe(i,i/10,duplicate)
            self.assertIsNone(m.current(i/10))
        m.observe(5,.5,np.zeros_like(self.im))
        self.assertEqual(m.last.seq,2)
        for i in (6,7):
            m.observe(i,i/10,self.im)
        self.assertEqual(m.events[-1]['kind'],'reacquired')

    def test_invalid_marks_and_out_of_order_updates(self):
        m = self.m
        self.assertFalse(m.mark(0,(1,2),0))
        self.assertFalse(m.mark(0,(150,90),0))
        self.assertFalse(m.mark(0,(68,68),2))
        m.observe(2,2,self.im)
        m.observe(1,3,self.im)
        self.assertEqual(m.seq,2)
        self.assertFalse(m.mark(0,(68,68),2))
        self.assertIsNone(m.origin)

    def test_grasp_height_and_release(self):
        m = self.m
        self.assertIsNone(m.grip('left',880,False))
        self.assertEqual(m.grip('left',800,True),0)
        self.assertEqual(m.grip('right',810,True),0)
        self.assertEqual(m.grip('left',865,True),65)
        self.assertEqual(m.grip('left',903,True),103)
        self.assertIsNone(m.grip('left',903,False))
        self.assertEqual(m.grip('left',850,True),0)
        self.assertEqual(m.grip('right',800,True),-10)
