"""Run in the simulator host's adapter environment without launching Kit."""
import os
import unittest
from unittest.mock import Mock, patch

from adapter.deploy import Loop


class CameraStrideTest(unittest.TestCase):
    def loop(self):
        env = Mock()
        env.is_episode_end.return_value = False
        with patch('adapter.deploy.Driver'), patch.object(Loop, 'observe'):
            loop = Loop(env, Mock())
        loop.observe = lambda: loop.steps
        loop.publish = Mock()
        return loop

    def check_ticks(self, expected):
        loop = self.loop()
        for _ in range(8):
            loop.act({})
        self.assertEqual([c.args[0] for c in loop.publish.call_args_list], expected)
        self.assertEqual(loop.env.take_action.call_count, 8)

    @patch.dict(os.environ, clear=True)
    def test_default_uses_every_observation(self):
        self.check_ticks(list(range(1, 9)))

    @patch.dict(os.environ, DUPLEX_CAMERA_STRIDE='4')
    def test_previous_cadence(self):
        self.check_ticks([4, 8])

    @patch.dict(os.environ, DUPLEX_CAMERA_STRIDE='0')
    def test_invalid_stride(self):
        with self.assertRaises(ValueError):
            self.loop()
