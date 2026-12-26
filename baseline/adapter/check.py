from deploy import Loop, Policy, PROFILE, ROOT
from rua import VisionCallback
import numpy as np,time,json
class Fixture:
    def __init__(self):self.steps=0
    def get_obs(self):
        state={}
        for arm,x in [('left',-.2995),('right',.3005)]:
            state[arm+'_arm_joint_state']=[0.]*6
            state[arm+'_ee_joint_state']=[1.]
            state[arm+'_ee_pose']=[x,-.3523,.9215,.70710678,0.,0.,.70710678]
        return dict(state=state,instruction='Offline interface check only',
         vision={k:dict(color=np.zeros((480,640,3),dtype=np.uint8)) for k in ('cam_head','cam_left_wrist','cam_right_wrist')})
    def take_action(self,a):
        assert len(a)==4
        self.steps+=1
        time.sleep(.04)
    def is_episode_end(self):return self.steps>=100
commands=iter([{'action':'left'},{'action':'open'},{'action':'done'}])
def decide(task,text,image):
    assert image.size==(1280,720)
    return next(commands)
with Policy(PROFILE,VisionCallback(decide),output=ROOT/'results'/'fixture',lookahead=True) as policy:
    loop=Loop(Fixture(),policy)
    reason=loop.run()
    print(reason,loop.steps,loop.actions)
    assert reason=='done' and len(loop.actions)==3 and all(a['status']=='completed' for a in loop.actions)
