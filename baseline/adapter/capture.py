"""Re-enact a command trace without instantiating any model client."""
import json
import os
from threading import Event
from types import SimpleNamespace
import numpy as np
from .rgbd import SurfaceTrack, View
from skyrua.state import parse_obs
from skyrua.vision.cameras import cameras_for


class Script:
    def __init__(self, rows, hold_ticks=0):
        self.hold_ticks = hold_ticks
        self.rows = rows
        self.messages = {}
        self.stop_event = Event()

    def submit(self, seq, images=None, status="", **kwargs):
        self.seq = seq
        self.messages[seq] = status

    def poll(self):
        if not self.rows:
            if self.hold_ticks:
                self.hold_ticks -= 1
                return None
            return SimpleNamespace(name='done', id=-1, frame=self.seq)
        if self.seq >= self.rows[0]['step']:
            return SimpleNamespace(id=len(self.rows), **self.rows.pop(0))

    def valid(self, *_): return True
    def reset(self, *_): pass
    def feedback(self, *args, **kwargs): pass
    def predict_next(self, *_): pass


def capture(env, loop_type, root):
    layout = int(env.env_seeds[0])
    index = layout
    shovel = os.getenv('DUPLEX_SHOVEL') == '1'
    validate = os.getenv('DUPLEX_VALIDATE') == '1'
    tracker = SurfaceTrack
    if validate:
        from .fusion import EqualFusionTrack
        tracker = EqualFusionTrack
    variants = os.getenv('DUPLEX_VARIANTS')
    heldout = os.getenv('DUPLEX_HELDOUT') == '1'
    if env.num_envs != 1 or layout not in range(2 if shovel else 5 if validate else 4 if variants else 6 if heldout else 1):
        raise ValueError('unexpected pickup layout')
    if heldout and layout == 0:
        env.success[0] = False
        env.is_episode_end()
        return
    out = root / 'results' / 'rgbd' / os.environ['ROBODOJO_RUN_ID']
    if variants:
        from pathlib import Path
        params = json.loads((Path(variants)/'variants.json').read_text())[layout]
        layout = params[0]
    if heldout or variants:
        out = out / str(index if validate else layout)
    out.mkdir(parents=True)
    print('RGBD_CAPTURE', out, flush=True)
    if variants:
        (out/'variant.json').write_text(json.dumps(params))
    truth = {}
    rotations = {}
    lm = env.reward_manager.func_parser.layout_manager
    target = lm.get_instance_name(label='target', env_idx=0)

    hints = {}

    class Recorder(loop_type):
        track = None
        attempted = False

        def execute(self, action):
            if not shovel and action.name == 'move_xy' and not self.attempted:
                self.attempted = True
                # Resolve the mark against the original observation, then catch up.
                def load(tick):
                    with np.load(out / f'{tick:04}.npz') as frame:
                        return {k:View(frame[k],frame[k+'_depth'],frame[k+'_pose'],frame[k+'_K'])
                                for k in self.views}
                try:
                    self.track = tracker(action.frame, load(action.frame)['head'], action.xy)
                except ValueError as error:
                    print('RGBD_MARK_FAILED', error, flush=True)
                if self.track:
                    for tick in range(action.frame+1, self.steps+1):
                        hints[tick] = self.track.update(tick, load(tick))
            return super().execute(action)

        def observe(self):
            raw = self.env.get_obs()
            snap = parse_obs(raw, self.steps, self.steps)
            arrays = {}
            self.views = {}
            for key, cam in cameras_for(snap).items():
                data = raw['vision']['cam_' + key]
                if self.steps == 0:
                    print('RGBD_KEYS', key, data.keys(), flush=True)
                depth = np.asarray(data['depth']).squeeze()
                assert depth.shape == snap.images[key].shape[:2]
                arrays[key] = snap.images[key]
                arrays[key+'_depth'] = depth.astype(np.float32)
                arrays[key+'_pose'] = cam.pose
                arrays[key+'_K'] = [cam.fx, cam.fy, cam.cx, cam.cy]
                self.views[key] = View(snap.images[key], depth, cam.pose, arrays[key+'_K'])
            if shovel:
                self.landmark.observe(snap.seq,snap.images,raw['vision'],cameras_for(snap))
                if self.landmark.track:
                    hints[self.steps] = self.landmark.track.evidence.latest
            if self.track and self.steps > self.track.tick:
                hints[self.steps] = self.track.update(self.steps,self.views)
                self.surface_hint = hints[self.steps]["hint"]
            np.savez(out / f'{self.steps:04}.npz', **arrays)
            xyz, quat = lm.get_instance_pose(inst_name=target, env_idx=0)
            rotations[self.steps] = [float(v) for v in quat]
            truth[self.steps] = [float(v) for v in xyz[:3]]
            return snap

    env.step_lim = 1500
    if shovel:
        if layout != 1:
            raise ValueError('expected shovel layout')
        fixture = 'shovel-lift.json' if os.getenv('DUPLEX_SHOVEL_LIFT') == '1' else 'shovel-recovery.json'
        rows = json.loads((root / 'fixtures' / fixture).read_text())
    elif heldout or (variants and layout != 0):
        trace = json.loads((root / 'fixtures' / f'layout-{layout}.json').read_text())
        rows = [dict(step=t, frame=f, name=n, xy=xy, mm=mm) for t,f,n,xy,mm in trace]
    else:
        rows = json.loads((root / 'fixtures/pickup.json').read_text())
    if variants and layout == 5:
        # Capture the initial tip and roll, omitting later repeated attempts.
        rows = [a for a in rows if a['step'] < 180]
    if validate:
        rows = [a for a in rows if a['name'] != 'done']
        if os.getenv('DUPLEX_EXTEND') == '1':
            # Hold through the original scoring window before the extra lift.
            step = rows[-1]['step']+32
            rows.append(dict(step=step,frame=step-1,name='move_z',xy=None,mm=40))
    if os.getenv('DUPLEX_MISS') == '1' or (validate and params[4]):
        # Negative control. Hold instead of closing, then execute the same lift.
        last_close = max(i for i, a in enumerate(rows) if a['name'] == 'close')
        rows.pop(last_close)
        print('RGBD_NEGATIVE_CONTROL', flush=True)
    (out / 'commands.json').write_text(json.dumps(rows))
    loop = Recorder(env, Script(rows, hold_ticks=20 if validate else 0))
    reason = loop.run()
    if loop.steps not in truth:
        loop.observe()
    if shovel:
        (out / 'messages.json').write_text(json.dumps(loop.policy.messages))
    (out / 'hints.json').write_text(json.dumps(hints))
    (out / 'rotation_wxyz.json').write_text(json.dumps(rotations))
    (out / 'truth.json').write_text(json.dumps(truth))
    (out / 'actions.json').write_text(json.dumps(loop.actions))
    print('RGBD_DONE', reason, loop.steps, truth[0], truth[loop.steps], flush=True)
    if not env.is_episode_end():
        env.success[0] = False
        env.is_episode_end()
