import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from score_rgbd import predict, score


class ReplayTest(unittest.TestCase):
    def test_rejected_click_counts_every_tick(self):
        with TemporaryDirectory() as path:
            folder = Path(path)
            arrays = {}
            for key in ('head','left_wrist','right_wrist'):
                arrays[key] = np.zeros((32,32,3),np.uint8)
                arrays[key+'_depth'] = np.zeros((32,32))
                arrays[key+'_pose'] = np.eye(4)
                arrays[key+'_K'] = [100,100,16,16]
            for tick in range(4):
                np.savez(folder/f'{tick:04}.npz', **arrays)
            history = predict(folder,dict(frame=0,step=2,xy=[16,16]))
            truth = {str(i):[0,0,0] for i in range(4)}
            for rows in history.values():
                stats = score(rows,truth,0)
                self.assertTrue(stats['mark_rejected'])
                self.assertEqual(stats['unknown_ticks'],2)
                self.assertIsNone(stats['mae_mm'])
                self.assertIsNone(stats['peak_estimate_mm'])

    def test_false_high_and_expired_track(self):
        truth = {'0':[0,0,.77], '1':[0,0,.85], '2':[0,0,.89]}
        rows = [dict(tick=1,lift_mm=101,state='single',sources=['head']),
                dict(tick=2,lift_mm=None,state='expired',sources=[])]
        stats = score(rows,truth,0)
        self.assertEqual(stats['false_high_ticks'],1)
        self.assertEqual(stats['mae_mm'],21)
        self.assertEqual(stats['last_valid'],1)
        self.assertEqual(stats['peak_truth_mm'],120)
        self.assertIsNone(stats['final_mm'])
