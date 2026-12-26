import unittest
from adapter.lift import LiftEvidence


class LiftTest(unittest.TestCase):
    def setUp(self):
        self.e = LiftEvidence()

    def feed(self, tick, **fields):
        row = dict(tick=tick, lift_mm=110, margin_mm=10, center_lift_mm=110,
                   sources=['head','left_wrist'], rotation_xyzw=[0,0,0,1])
        row.update(fields)
        return self.e.update(row)['verdict']

    def test_consecutive_and_loss(self):
        self.assertEqual([self.feed(i) for i in range(3)],
                         ['unconfirmed','unconfirmed','supported'])
        self.assertEqual(self.feed(3,sources=[]),'unknown')
        self.assertNotIn('110',self.e.hint())
        self.assertEqual(self.feed(4),'unconfirmed')
        self.assertEqual(self.feed(5),'unconfirmed')
        self.assertEqual(self.feed(7),'unconfirmed')

    def test_never_confirm_weak_evidence(self):
        for change in [dict(sources=['head']),dict(rotation_xyzw=None),
                       dict(rotation_xyzw=[.5,0,0,.866]),dict(center_lift_mm=None)]:
            for i in range(4):
                self.assertEqual(self.feed(i,**change),'uncertain')

    def test_margin_and_yaw(self):
        for i in range(4):
            self.assertEqual(self.feed(i,margin_mm=11),'unconfirmed')
        self.assertEqual(self.feed(4,lift_mm=75),'below')
        for i in range(5,8):
            self.feed(i,rotation_xyzw=[0,0,1,0])
        self.assertIn('100mm supported',self.e.hint())

    def test_no_measurement(self):
        self.assertIn('unknown',self.e.hint())
        for value in (None, float('nan'),float('inf')):
            self.assertEqual(self.feed(0,lift_mm=value),'unknown')

    def test_shovel_false_high_is_private(self):
        self.feed(232, lift_mm=136, margin_mm=13, sources=['head'])
        self.assertEqual(self.e.latest['lift_mm'],136)
        self.assertEqual(self.e.hint(),'lift uncertain; verify 100mm before done')

    def test_no_numbers_while_waiting_for_confirmation(self):
        for tick in (1,2):
            self.feed(tick,lift_mm=132,margin_mm=9)
            self.assertEqual(self.e.hint(),'lift unconfirmed; verify 100mm before done')
        self.feed(3,lift_mm=132,margin_mm=9)
        self.assertIn('~132mm',self.e.hint())
        self.feed(4,sources=[])
        self.assertEqual(self.e.hint(),'lift unknown; verify 100mm before done')

    def test_below_is_conditional_on_grasp(self):
        self.feed(0,lift_mm=75)
        self.assertEqual(self.e.hint(),'lift ~75mm; if held lift to 100mm before done')
