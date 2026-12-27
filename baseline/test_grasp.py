import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock
import numpy as np
from adapter.grasp import pickup, plan, project, segment
from test_rgbd import camera


def block():
    view = camera()
    view.depth[:] = .235
    view.depth[44:57,30:71] = .205
    return view


def driver():
    d = Mock()
    d.rig.table_z = .765
    d.rig.gripper.gap.return_value = .089
    d.squeezing.return_value = False
    d.now.arms = {'right':NS(gripper=1.)}
    d.grasp_pose.return_value = np.eye(4)
    d.grasp_pose.return_value[2,3] = .92
    d.chain_goto.side_effect = lambda *args,**kw: NS(ok=True,chain=1,angles=[90,0,0],at=kw['xyz'])
    d.goto.return_value = NS(ok=True,halt='')
    d.gripper.return_value = NS(refused=False,halt='')
    d.holding.return_value = False
    return d


class GraspTest(unittest.TestCase):
    def test_angle_width_and_mark(self):
        view = block()
        points,seed = segment(view,(50,50),.765)
        self.assertEqual(project(view,seed),(50,50))
        g = plan(points,seed,.765,.089)[0]
        self.assertAlmostEqual(abs(g.yaw),90)
        self.assertAlmostEqual(g.width,.0246,places=4)
        self.assertGreater(g.xyz[2],.78)
        self.assertFalse(plan(points,seed,.765,.02))

    def test_reject_missing_surface(self):
        for xy in [(1,1),(-1,25),(800,50)]:
            with self.assertRaises(ValueError):
                segment(block(),xy,.765)

    def test_start_requires_open_gripper(self):
        d = driver()
        d.squeezing.return_value = True
        self.assertEqual(pickup(d,'right',(50,50),block,[]),'expected open gripper')
        d.goto.assert_not_called()

    def test_no_motion_if_ik_fails(self):
        d = driver()
        d.chain_goto.side_effect = None
        d.chain_goto.return_value = NS(ok=False)
        self.assertEqual(pickup(d,'right',(50,50),block,[]),'no reachable grasp')
        d.goto.assert_not_called()

    def test_retry_after_empty_close(self):
        d = driver()
        d.carrying.side_effect = [False,True,True,True]
        log = []
        result = pickup(d,'right',(50,50),block,log)
        self.assertIn('awaiting',result)
        self.assertNotEqual(log[0]['xyz'],log[3]['xyz'])
        self.assertEqual([c.args[1] for c in d.gripper.call_args_list],['close','open','close'])

    def test_slip_and_retry_budget(self):
        d = driver()
        d.carrying.side_effect = [True,False]
        log = []
        self.assertEqual(pickup(d,'right',(50,50),block,log,1),'attempt budget')
        self.assertEqual(log[1]['failure'],'probe')

    def test_never_release_possible_payload(self):
        d = driver()
        d.carrying.return_value = False
        d.holding.return_value = None
        self.assertIn('possible payload',pickup(d,'right',(50,50),block,[]))
        d.gripper.assert_called_once_with('right','close')

    def test_tall_surface_adjusts_hover(self):
        view = block()
        view.depth[44:57,30:71] = .087
        log = []
        pickup(driver(),'right',(50,50),lambda:view,log)
        self.assertAlmostEqual(log[0]['clearance'],.178)

    def test_lower_hover_after_approximate_ik(self):
        d = driver()
        def approximate(*args,**kw):
            pitch = 83 if kw['xyz'][2]>.93 else 90
            return NS(ok=True,chain=1,angles=[pitch,0,0],at=kw['xyz'])
        d.chain_goto.side_effect = approximate
        log = []
        pickup(d,'right',(50,50),block,log)
        self.assertEqual(log[0]['clearance'],.14)

    def test_lost_mark_stops_retry(self):
        d = driver()
        d.carrying.return_value = False
        empty = block()
        empty.depth[:] = .235
        frames = iter([block(),empty])
        log = []
        reason = pickup(d,'right',(50,50),lambda:next(frames),log)
        self.assertEqual(reason,'no surface at mark')
        self.assertEqual(sum('attempt' in row for row in log),1)

    def test_blocked_retreat_stops_retry(self):
        d = driver()
        d.carrying.return_value = False
        d.home.return_value = NS(ok=False)
        self.assertEqual(pickup(d,'right',(50,50),block,[]),'blocked return home')
