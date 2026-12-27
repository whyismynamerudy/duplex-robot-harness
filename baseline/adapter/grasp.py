"""Top-down grasp candidates from a head-camera mark and calibrated depth."""
from dataclasses import dataclass
import cv2
import numpy as np


@dataclass(frozen=True)
class Grasp:
    xyz: tuple
    yaw: float
    width: float


def segment(view, pixel, table):
    """Restrict to the depth island under the mark, split across occlusion edges."""
    x,y = map(int,pixel)
    h,w = view.depth.shape
    if not (0 <= x < w and 0 <= y < h):
        raise ValueError('mark outside camera')
    l,t = max(0,x-90),max(0,y-90)
    v,u = np.where(view.valid()[t:y+91,l:x+91])
    p = view.points(u+l,v+t)
    dist = (u+l-x)**2+(v+t-y)**2
    valid = (p[:,2]>table+.003)&(p[:,2]<table+.155)
    if not np.any(valid & (dist<=25)):
        raise ValueError('no surface at mark')
    seed = p[np.argmin(np.where(valid,dist,np.inf))]
    valid &= (np.linalg.norm(p[:,:2]-seed[:2],axis=1)<.098)&(p[:,2]<seed[2]+.035)
    z = np.zeros((181,181),np.float32)
    z[v[valid],u[valid]] = p[valid,2]
    edge = np.zeros_like(z,bool)
    for a,e in ((z,edge),(z.T,edge.T)):
        e[1:] |= (a[1:]>0)&(a[:-1]>0)&(abs(a[1:]-a[:-1])>.018)
    _,labels = cv2.connectedComponents(((z>0)&~edge).astype('uint8'))
    ids = labels[v,u]
    candidates = []
    for k in np.unique(ids[dist<=36]):
        if not k:
            continue
        points = p[ids==k]
        if len(points)>=24:
            candidates.append((np.min(dist[ids==k]),-len(points),int(k)))
    if not candidates:
        raise ValueError('insufficient connected depth')
    return p[ids==min(candidates)[2]], seed


def plan(points, seed, table, opening):
    """Rank local cross-sections with finger clearance and material on both sides."""
    if len(points)<24 or not np.isfinite(points).all():
        return []
    center = np.median(points[:,:2],axis=0)
    _,axes = np.linalg.eigh(np.cov((points[:,:2]-center).T))
    options = []
    for axis in (axes[:,0],axes[:,1]):
        along = np.array([-axis[1],axis[0]])
        s = (points[:,:2]-center)@along
        across = (points[:,:2]-center)@axis
        yaw = (np.degrees(np.arctan2(axis[1],axis[0]))+90)%180-90
        for offset in [0,-.012,.012,-.024,.024,-.036,.036]:
            band = abs(s-offset)<.010
            if band.sum()<18 or np.ptp(s[band])<.012:
                continue
            low,high = np.quantile(across[band],[.02,.98])
            width = high-low
            if not .005 < width < opening-.009:
                continue
            mid = (low+high)/2
            xy = center+offset*along+mid*axis
            top = np.quantile(points[band,2],.9)-table
            # Keep the palm above tall objects instead of descending to mid-height.
            height = max(.016,top*.48,top-.040)
            # Reject sections that would put material under an open pad.
            obstruction = (abs(s-offset)<.013)&(abs(across-mid)>opening/2-.003)
            if np.any(obstruction & (abs(across-mid)<opening/2+.010)):
                continue
            cost = np.linalg.norm(xy-seed[:2])*.6+abs(offset)*.65+width*.32
            options.append((cost,Grasp(tuple(map(float,(*xy,table+height))),float(yaw),float(width))))
    return [g for _,g in sorted(options,key=lambda pair:pair[0])]


def project(view, point):
    x,y,z = (np.asarray(point)-view.pose[:3,3])@view.pose[:3,:3]
    if z>=0:
        raise ValueError('behind camera')
    fx,fy,cx,cy = view.intrinsics
    return round(cx-fx*x/z),round(cy+fy*y/z)


def path_for(g, table, clearance=.175):
    x,y,z = g.xyz
    return [dict(xyz=[x,y,table+clearance],pitch=90,roll=0,yaw=g.yaw,path='line'),
            dict(xyz=[x,y,z],path='line',gentle=True),
            dict(xyz=[x,y,z+.025],path='line',gentle=True),
            dict(xyz=[x,y,z+.135],path='line')]


def feasible(driver, arm, path):
    after = None
    for i,step in enumerate(path):
        if i==2:
            after = driver.chain_gripper(arm,'close',after=after).chain
        move = driver.chain_goto(arm,after=after,**step)
        if not move.ok or move.chain is None:
            return False
        # The driver can accept an approximate IK solution in a dry run
        # that fails its five-degree execution tolerance.
        if abs(move.angles[0]-90)>4.5 or np.linalg.norm(np.subtract(move.at,step['xyz']))>.009:
            return False
        after = move.chain
    return True


def pickup(driver, arm, pixel, camera, log, attempts=3):
    """Bounded recovery. camera() supplies the current calibrated head view."""
    table = driver.rig.table_z
    opening = driver.rig.gripper.gap(1.,False)
    tried = []
    original = None
    if driver.squeezing(arm) or driver.now.arms[arm].gripper < .95:
        return 'expected open gripper'
    for attempt in range(attempts):
        view = camera()
        if original is not None:
            pixel = project(view,original)
        try:
            points,seed = segment(view,pixel,table)
        except ValueError as exc:
            return str(exc)
        if original is None:
            original = seed
        elif np.linalg.norm(seed-original)>.045:
            return 'target moved or occluded'
        options = plan(points,seed,table,opening)
        for g in options:
            if any(np.linalg.norm(np.subtract(g.xyz,old.xyz))<.009 and
                   abs((g.yaw-old.yaw+90)%180-90)<15 for old in tried):
                continue
            minimum = float(points[:,2].max()-table+.03)
            for clearance in (max(.175,minimum),.14):
                if clearance < minimum:
                    continue
                path = path_for(g,table,clearance)
                if feasible(driver,arm,path):
                    break
            else:
                continue
            break
        else:
            return 'no reachable grasp'
        tried.append(g)
        log.append(dict(attempt=attempt+1,xyz=g.xyz,yaw=g.yaw,width=g.width,clearance=clearance))
        for i,stage in enumerate(('hover','descend','probe','lift')):
            if i==2:
                grip = driver.gripper(arm,'close')
                if grip.refused or grip.halt or not driver.carrying(arm):
                    log.append(dict(failure='close',reading=float(driver.now.arms[arm].gripper)))
                    break
            move = driver.goto(arm,**path[i])
            if not move.ok or move.halt or (i>=2 and not driver.carrying(arm)):
                log.append(dict(failure=stage,detail=str(move)[:200]))
                break
        else:
            return 'lift executed, awaiting independent verification'
        if driver.holding(arm) is not False:
            return 'stop with possible payload'
        opened = driver.gripper(arm,'open')
        if opened.refused or opened.halt:
            return 'blocked opening'
        above = driver.grasp_pose(arm)[:3,3].copy()
        if above[2] < table+clearance-.005:
            above[2] = table+clearance
            move = driver.goto(arm,xyz=above,path='line')
            if not move.ok or move.halt:
                return 'blocked retreat'
        if not driver.home(arm).ok:
            return 'blocked return home'
        log.append(dict(recovery='reobserve'))
    return 'attempt budget'
