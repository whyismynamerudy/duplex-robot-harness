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
