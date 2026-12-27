"""Offline-only closed-loop RoboDojo evaluation using saved policy marks."""
import json
import os
import numpy as np
from skyrua.motion.driver import MotionError
from skyrua.state import parse_obs
from skyrua.vision.cameras import cameras_for
from .capture import Script
from .grasp import pickup
from .rgbd import View


def probe(env, root, loop_type, ended):
    layout = int(env.env_seeds[0])
    mark = json.loads((root/'fixtures/grasp-marks.json').read_text())[str(layout)]
    out = root/'results/grasp'/os.environ['ROBODOJO_RUN_ID']
    out.mkdir(parents=True,exist_ok=True)
    print('GRASP_PROBE',out,layout,flush=True)

    class Offline(loop_type):
        def observe(self):
            raw = self.env.get_obs()
            snap = parse_obs(raw,self.steps,self.steps)
            cam = cameras_for(snap)['head']
            depth = np.asarray(raw['vision']['cam_head']['depth']).squeeze()
            if depth.shape != snap.images['head'].shape[:2]:
                raise ValueError('unaligned depth')
            self.view = View(snap.images['head'],depth,cam.pose,[cam.fx,cam.fy,cam.cx,cam.cy])
            return snap

        def publish(self,s):
            pass

    env.step_lim = 1500
    lm = env.reward_manager.func_parser.layout_manager
    target = lm.get_instance_name(label='target',env_idx=0)
    def truth():
        return float(lm.get_instance_pose(inst_name=target,env_idx=0)[0][2])
    initial = truth()
    loop = Offline(env,Script([]))
    log = []
    if os.getenv('DUPLEX_SKIP_CLOSE') == '1':
        # Fault injection only at execution. Leave planning and grip feedback intact.
        gripper = loop.driver.gripper
        def skip_once(arm, opening):
            if opening == 'close':
                loop.driver.gripper = gripper
                log.append(dict(injected='skip first close'))
                return gripper(arm,'open')
            return gripper(arm,opening)
        loop.driver.gripper = skip_once
    try:
        reason = pickup(loop.driver,mark['arm'],mark['pixel'],lambda:loop.view,log)
    except ended:
        reason = 'environment ended'
    except MotionError as exc:
        reason = str(exc)
    if not env.is_episode_end():
        env.success[0] = False
        env.is_episode_end()
    result = dict(layout=layout,passed=bool(env.success[0]),lift_mm=round((truth()-initial)*1000,2),
                  steps=loop.steps,reason=reason,events=log)
    (out/f'{layout}.json').write_text(json.dumps(result,indent=2))
    print('GRASP_RESULT',json.dumps(result),flush=True)
