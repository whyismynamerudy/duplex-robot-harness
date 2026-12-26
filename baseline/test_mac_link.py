import unittest
from unittest.mock import Mock, patch
from adapter.mac_link import MacPolicy


class LeaseTest(unittest.TestCase):
    def setUp(self):
        self.link = MacPolicy()
        self.link.rpc = Mock()
        self.clock = patch('adapter.mac_link.time.monotonic', return_value=10)
        self.now = self.clock.start()
        self.addCleanup(self.clock.stop)
        self.dispatch('a')

    def dispatch(self, key):
        self.link.rpc.return_value = dict(id=key, valid_for_ms=100)
        self.assertEqual(self.link.poll().id, key)
        self.link.rpc.return_value = True

    def test_fresh_motion_can_continue_beyond_source_deadline(self):
        self.assertTrue(self.link.valid('a'))
        self.now.return_value = 11
        self.assertTrue(self.link.valid('a'))
        self.link.rpc.return_value = False
        self.assertFalse(self.link.valid('a'))
        self.assertEqual(self.link.rpc.call_count, 4)

    def test_expired_before_first_tick_stays_blocked(self):
        self.now.return_value = 10.11
        self.assertFalse(self.link.valid('a'))
        self.assertFalse(self.link.valid('a'))

    def test_new_action_gets_its_own_deadline(self):
        self.assertTrue(self.link.valid('a'))
        self.dispatch('b')
        self.now.return_value = 10.2
        self.assertFalse(self.link.valid('b'))

    def test_stop_interrupts_motion(self):
        self.assertTrue(self.link.valid('a'))
        self.link.stop_event.set()
        self.assertFalse(self.link.valid('a'))
