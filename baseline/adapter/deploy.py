"""Single-environment reconstruction of RoboParty's general_pickup loop.
Optional spatial hints use camera frames, tool feedback and prior commands only.
"""
import json, os, time
from pathlib import Path
import numpy as np
from rua import Policy, Skydive
from rua.serve import parsed_profile
from skyrua.state import parse_obs
from skyrua.motion.driver import Driver, MotionError, display_angles
from skyrua.vision.cameras import cameras_for

ROOT = Path(__file__).resolve().parents[1]
PROFILE = parsed_profile(json.loads((ROOT/'rua/examples/direct.json').read_text()))

class End(Exception): pass
class Revoked(Exception): pass

class Loop:
    def __init__(self,env,policy):
        self.env, self.policy = env, policy
        self.arm = self.current = None
        self.steps = self.holds = 0
        # The simulator already produces an RGB observation on each control tick.
        # Publish every tick by default. A stride of 4 reproduces the old cadence.
        self.camera_stride = int(os.environ.get('DUPLEX_CAMERA_STRIDE', '1'))
        if self.camera_stride < 1:
            raise ValueError('DUPLEX_CAMERA_STRIDE must be positive')
        self.times = {}
        self.actions = []
        self.grasp_frames = None
        if os.getenv('DUPLEX_GRASP_ACTION') == '1':
            from collections import deque
            self.grasp_frames = deque(maxlen=16)
        self.landmark = None
        if os.getenv('DUPLEX_LANDMARK') == '1':
            from .landmark import Landmark
            self.landmark = Landmark(lift=os.getenv('DUPLEX_LIFT') == '1')
        self.driver = Driver(self,self.observe())
        self.memory = None
        self.surface_hint = None
        if os.getenv('DUPLEX_SPATIAL') == '1':
            if os.getenv('DUPLEX_TIMING_CHECK')!='1' or os.getenv('DUPLEX_LIVE'):
                raise RuntimeError('Spatial prototype is restricted to offline timing probes')
            from .spatial import SpatialMemory
            self.memory = SpatialMemory()

    def observe(self):
        raw = self.env.get_obs()
        snap = parse_obs(raw,self.steps,self.steps)
        if self.grasp_frames is not None:
            from .rgbd import View
            cam = cameras_for(snap)['head']
            depth = np.asarray(raw['vision']['cam_head']['depth']).squeeze()
            if depth.shape != snap.images['head'].shape[:2]:
                raise ValueError('unaligned grasp depth')
            head = View(snap.images['head'].copy(),depth.copy(),cam.pose.copy(),
                        [cam.fx,cam.fy,cam.cx,cam.cy])
            self.grasp_frames.append((snap.seq,head))
        if self.landmark:
            self.landmark.observe(snap.seq,snap.images,raw['vision'],cameras_for(snap))
        return snap

    def publish(self,s):
        stamp = time.monotonic()
        self.times[s.seq] = stamp
        status = [f"selected: {self.arm}"]
        for key,arm in s.arms.items():
            p = self.driver.grasp_pose(key)[:3,3]
            status.append(f"{key} xyz mm {np.rint(1000*p).astype(int).tolist()} grip {arm.gripper:.2f}")
        if self.memory is not None:
            m = self.memory
            m.observe(s.seq,stamp,s.images['head'])
            tools = []
            progress = None
            for key,arm in s.arms.items():
                xyz = arm.flange[:3,3] + arm.flange[:3,0]*self.driver.rig.grasp_reach
                x,y,z = np.rint(xyz*1000).astype(int)
                tools.append(f'{key[0].upper()} {x},{y},{z} g{arm.gripper:.2f}')
                if key == self.arm:
                    holding = self.driver.grasped[key] and self.driver.squeezing(key)
                    thresholds = self.driver.rig.gripper
                    progress = m.grip(key,float(xyz[2]*1000),
                                      holding and thresholds.closed < arm.gripper < thresholds.jammed)
            hint = m.hint(stamp)
            if progress is not None:
                hint = f'tool dz {progress:+}mm since grasp? verify object | {hint}'
            status = [f'{self.arm} {hint}', *tools]
        if self.landmark:
            status = [self.landmark.hint(), f'arm {self.arm}']
            for key,arm in s.arms.items():
                xyz = np.rint(self.driver.grasp_pose(key)[:3,3]*1000).astype(int)
                status.append(f'{key[0].upper()} {xyz[0]},{xyz[1]},{xyz[2]} g{arm.gripper:.2f}')
        if self.surface_hint:
            status.insert(0, self.surface_hint)
        if self.landmark and self.landmark.lift:
            # Preserve the entire advisory within the RUA 120-character limit.
            if len(" | ".join(status)) > 120:
                status[0] = status[0].split(" | ")[0]
            if len(" | ".join(status)) > 120:
                raise ValueError("lift advisory exceeds policy status budget")
        self.policy.submit(s.seq,dict(head=s.images['head'], left=s.images['left_wrist'],
            right=s.images['right_wrist'])," | ".join(status),captured=stamp)

    def act(self,joints):
        if self.current and not self.policy.valid(self.current.id):
            raise Revoked()
        if self.current and 'frame_to_execution_ms' not in self.actions[-1]:
            self.actions[-1]['frame_to_execution_ms']=1000*(time.monotonic()-self.times[self.current.frame])
        self.env.take_action(joints)
        self.steps+=1
        if self.env.is_episode_end() or self.steps>=1500: raise End()
        s=self.observe()
        if self.steps % self.camera_stride == 0:
            self.publish(s)
        return s

    def grasp(self,a):
        from .grasp import pickup, segment
        from .landmark import Landmark
        if self.grasp_frames is None or a.camera != 'head':
            return False,'grasp unavailable'
        source = next((view for seq,view in self.grasp_frames if seq==a.frame),None)
        if source is None:
            return False,'expired grasp frame'
        current = self.grasp_frames[-1][1]
        try:
            _,anchor = segment(source,a.xy,self.driver.rig.table_z)
            _,now = segment(current,a.xy,self.driver.rig.table_z)
        except ValueError as error:
            return False,str(error)
        if np.linalg.norm(anchor-now)>.015:
            return False,'target moved since selection'
        self.landmark = Landmark(lift=True)
        self.landmark.frames.append((a.frame,source))
        self.landmark.mark(a.frame,a.xy)
        events = []
        self.actions[-1].update(pixel=list(a.xy),arm=self.arm,grasp=events)
        reason = pickup(self.driver,self.arm,a.xy,lambda:self.grasp_frames[-1][1],events)
        self.actions[-1]['reason'] = reason
        return reason.startswith('lift executed'),reason

    def execute(self,a):
        name,arm,d=a.name,self.arm,self.driver
        if name in ('left','right'):
            self.arm=name
            return True,'selected '+name
        if name=='done':return True,'finish requested'
        if not arm:return False,'select arm first'
        if name=='grasp':
            return self.grasp(a)
        if name in ('open','close'):
            result=d.gripper(arm,name)
            return not result.refused and not result.halt,str(result)
        if name=='move_xy' and self.landmark:
            self.landmark.mark(a.frame,a.xy)
        if name=='move_xy' and self.memory is not None and self.memory.origin is None:
            self.memory.mark(a.frame, a.xy, time.monotonic())
        pos=d.grasp_pose(arm)
        dst=pos[:3,3].copy()
        angles={}
        if name=='vertical':angles=dict(pitch=90,roll=0)
        elif name in ('cw','ccw'):
            yaw=display_angles(pos[:3,:3])[1]
            angles=dict(yaw=yaw+(15 if name=='ccw' else -15))
        elif name=='move_z':dst[2]+=a.mm/1000
        elif name=='move_xy':
            cam=cameras_for(d.now)['head']
            if d.now.images['head'].shape[:2]!=(cam.height,cam.width):
                return False,'head calibration mismatch'
            origin,ray=cam.ray(a.xy)
            if abs(ray[2])<1e-6:return False,'invalid projection'
            t=(dst[2]-origin[2])/ray[2]
            if t<=0:return False,'behind camera'
            delta=(origin+t*ray-dst)[:2]
            dst[:2]+=delta*min(1,.12/max(1e-9,np.linalg.norm(delta)))
        else:return False,'unsupported'
        if not angles:self.policy.predict_next(a.id,f'{arm} xyz mm {np.rint(dst*1000).astype(int).tolist()}')
        result=d.goto(arm,xyz=dst,path='line',**angles)
        return result.ok,str(result)

    def run(self):
        self.policy.reset(self.driver.now.instruction)
        self.publish(self.driver.now)
        try:
            while not self.policy.stop_event.is_set():
                a=self.policy.poll()
                if not a:
                    self.holds+=1
                    self.driver.send()
                    continue
                self.current=a
                self.actions.append(dict(action=a.name,frame=a.frame,step=self.steps))
                try:
                    if self.memory is not None and a.name=='open':
                        self.memory.grip(self.arm,0,False)
                    ok,detail=self.execute(a)
                    if self.memory is not None and a.name=='close' and ok:
                        z = self.driver.grasp_pose(self.arm)[2,3]
                        self.memory.grip(self.arm,float(z*1000),self.driver.carrying(self.arm))
                    status='completed' if ok else 'failed'
                except Revoked:
                    status,detail='cancelled','motion lease expired'
                    self.driver=Driver(self,self.observe())
                except MotionError as e:
                    status,detail='failed',str(e)
                self.current=None
                self.actions[-1]['status']=status
                self.policy.feedback(a.id,status,detail,endpoint_ok=status=='completed')
                if a.name=='done':return 'done'
            return 'backend stopped'
        except End:return 'environment ended'

def make_policy(backend, output):
    if os.getenv('DUPLEX_SOCKET'):
        from .mac_link import MacPolicy
        return MacPolicy()
    return Policy(PROFILE,backend(),output=output,lookahead=backend is Skydive)

def eval_one_episode(TASK_ENV,model_client):
    if os.getenv('DUPLEX_RGBD') == '1':
        if os.getenv('DUPLEX_SCENE_CHECK') != '1' or os.getenv('DUPLEX_LIVE'):
            raise RuntimeError('RGB-D replay is offline only')
        if os.getenv('DUPLEX_GRASP') == '1':
            if os.getenv('DUPLEX_SOCKET'):
                raise RuntimeError('grasp probe requires a disconnected bridge')
            from .grasp_probe import probe
            return probe(TASK_ENV, ROOT, Loop, End)
        from .capture import capture
        return capture(TASK_ENV, Loop, ROOT)
    offline_grasp = os.getenv('DUPLEX_GRASP_ACTION')=='1' and os.getenv('DUPLEX_SCENE_CHECK')=='1'
    if offline_grasp and os.getenv('DUPLEX_LIVE'):
        raise RuntimeError('offline grasp requires disconnected service')
    if os.getenv('DUPLEX_SCENE_CHECK')=='1' and not offline_grasp:
        from PIL import Image
        env=TASK_ENV
        snap=parse_obs(env.get_obs(),0,0)
        layout=int(env.env_seeds[0])
        timing=os.getenv('DUPLEX_TIMING_CHECK')=='1'
        if timing and (not os.getenv('DUPLEX_SOCKET') or os.getenv('DUPLEX_LIVE')):
            raise RuntimeError('Timing check requires the offline bridge')
        out=ROOT/'results'/('timing-check' if timing else 'scene-check')/str(layout)
        out.mkdir(exist_ok=True,parents=True)
        assert layout in range(6) and env.num_envs==1
        for key,image in snap.images.items():
            print(key,image.shape,image.std(),flush=True)
            assert image.shape==(480,640,3) and image.std()>1
            Image.fromarray(image).save(out/(key+'.png'))
        hold={}
        for name,arm in snap.arms.items():
            hold[name+'_arm_joint_state']=arm.joints.tolist()
            hold[name+'_ee_joint_state']=[arm.gripper]
        for _ in range(4):env.take_action(hold)
        assert env.take_action_cnt[0]==4
        if os.getenv('DUPLEX_MOTION_CHECK')=='1':
            from rua import VisionCallback
            commands=iter([{'action':'left'},{'action':'move_z','mm':10},{'action':'done'}])
            with make_policy(lambda: VisionCallback(lambda *_:next(commands)),out) as policy:
                loop=Loop(env,policy)
                checked_arm='right' if loop.memory is not None else 'left'
                origin=loop.driver.grasp_pose(checked_arm)[:3,3].copy()
                reason=loop.run()
                movement=(loop.driver.grasp_pose(checked_arm)[:3,3]-origin)*1000
                print('OFFLINE_MOTION',layout,reason,movement,loop.actions,flush=True)
                if timing and loop.memory is not None:
                    print('SPATIAL_EVENTS',json.dumps(loop.memory.events),flush=True)
                    assert loop.memory.origin is not None
                if timing:
                    # Exercises repeated commands, including intentionally expired ones.
                    assert reason=='done' and loop.actions[-1]['action']=='done'
                    assert any(a['action']=='move_z' and a['status']=='completed' for a in loop.actions)
                    print('TIMING_CHECK_COMPLETE',layout,loop.steps,flush=True)
                else:
                    assert reason=='done' and abs(movement[2]-10)<4
        print('SCENE_CHECK_PASS',layout,snap.instruction,flush=True)
        env.success[0]=False
        env.is_episode_end()
        return
    if not offline_grasp and os.getenv('DUPLEX_LIVE')!='1':raise RuntimeError('Live service is opt-in')
    env=TASK_ENV
    if env.num_envs!=1 or env.task_name!='general_pickup':raise ValueError('single general_pickup required')
    layout=int(env.env_seeds[0])
    if layout not in range(6) or int(env.eval_seed)!=0:raise ValueError('unexpected layout or seed')
    env.step_lim=1500
    parser=env.reward_manager.func_parser
    lm=parser.layout_manager
    target=lm.get_instance_name(label='target',env_idx=0)
    initial=float(parser.pre_state[0][target]['pose'][2])
    if os.getenv('DUPLEX_GRASP_ACTION')=='1' and os.getenv('LIVE_LAYOUTS')!='6' and layout != 3:
        raise ValueError('expected white car layout')
    output=ROOT/'results'/('grasp-bridge' if offline_grasp else 'live')
    if not os.getenv('DUPLEX_SOCKET'):
        raise RuntimeError('Live Skydive requires the Mac bridge')
    from .mac_link import MacPolicy
    with MacPolicy() as policy:
        loop=Loop(env,policy)
        start=time.monotonic()
        reason=loop.run()
        elapsed=time.monotonic()-start
        if not env.is_episode_end():
            env.success[0]=False
            env.is_episode_end()
        final=float(lm.get_instance_pose(inst_name=target,env_idx=0)[0][2])
        result=dict(layout=layout,seed=0,camera_stride=loop.camera_stride,end=reason,steps=loop.steps,holds=loop.holds,wall_s=elapsed,
                    passed=bool(env.success[0]),final_lift_mm=1000*(final-initial),actions=loop.actions)
        if loop.landmark:
            result['memory'] = loop.landmark.summary()
        (output/policy.run_id).mkdir(parents=True,exist_ok=True)
        (output/policy.run_id/'episode.json').write_text(json.dumps(result,indent=2))
        if offline_grasp:
            assert result['passed'] and [a['action'] for a in loop.actions]==['right','grasp']
            print('GRASP_BRIDGE_PASS',policy.run_id,flush=True)
