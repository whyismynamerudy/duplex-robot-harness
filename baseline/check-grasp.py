"""Mac-only command contract tests, without starting a model or simulator."""
import json
from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest

client = runpy.run_path(str(Path(__file__).with_name('mac-client.py')))
from PIL import Image
from rua import Policy, VisionCallback
from rua.policy import resolve_command


class GraspCommand(unittest.TestCase):
    def setUp(self):
        self.base = client['parsed_profile'](json.loads(Path('.mac/rua/examples/direct.json').read_text()))
        self.profile = client['grasp_profile'](self.base)
        self.obs = SimpleNamespace(images={'head': Image.new('RGB',(640,480))})

    def test_only_enabled_in_grasp_mode(self):
        for profile, allowed, rejected in [(self.base,'move_xy','grasp'),(self.profile,'grasp','move_xy')]:
            command = dict(action=allowed,x=639,y=479)
            self.assertEqual(resolve_command(profile,self.obs,json.dumps(command)),(allowed,'head',(639,479),None))
            command['action'] = rejected
            self.assertIsNone(resolve_command(profile,self.obs,command))

    def test_reject_invalid_coordinates_and_fields(self):
        for x,y in [(-1,0),(0,480),(640,0),(True,0),(0,2.5)]:
            self.assertIsNone(resolve_command(self.profile,self.obs,dict(action='grasp',x=x,y=y)))
        for payload in ['{"action":"grasp","x":1,"x":2,"y":3}',dict(action='grasp'),
                        dict(action='grasp',x=0,y=0,arm='right'),dict(action='move_z',mm=10)]:
            self.assertIsNone(resolve_command(self.profile,self.obs,payload))

    def test_batch_goal_guard(self):
        check = client['check_grasp_goal']
        for index, target in enumerate(client['GRASP_TARGETS']):
            check('live-grasp-six', index, 'Pick up the '+target+' by 10 cm.')
            with self.assertRaises(RuntimeError):
                check('live-grasp-six', (index+1)%6, target)
            if index != 3:
                with self.assertRaises(RuntimeError):
                    check('live-grasp', 0, target)

    def test_prompt_and_controls(self):
        policy = Policy(self.profile,VisionCallback(lambda *_:None))
        policy.goal = 'Test'
        policy.correction = ''
        prompt = policy._prompt()
        self.assertIn('{"action":"grasp","x":X,"y":Y}',prompt)
        self.assertNotIn('move_xy',prompt)
        for action in ('left','right','cancel','done'):
            self.assertEqual(resolve_command(self.profile,self.obs,dict(action=action))[0],action)


if __name__ == '__main__':
    unittest.main()
