"""One segmented surface per click. Inputs are calibrated images only."""
from dataclasses import dataclass
from itertools import combinations
import numpy as np
import cv2


@dataclass
class View:
    rgb: np.ndarray
    depth: np.ndarray  # optical-axis metres
    pose: np.ndarray   # camera to world, right/up/back
    intrinsics: np.ndarray

    def points(self, u, v):
        fx, fy, cx, cy = self.intrinsics
        d = self.depth[v, u]
        rays = np.column_stack(((u-cx)/fx, (cy-v)/fy, -np.ones(len(u))))
        return (rays * d[:, None]) @ self.pose[:3, :3].T + self.pose[:3, 3]

    def valid(self):
        return np.isfinite(self.depth) & (self.depth > 0)


class SurfaceTrack:
    """Positions are world metres. Tick numbers belong to a single episode."""
    def __init__(self, tick, head, xy, table_z=.765):
        x, y = xy
        h, w = head.depth.shape
        if not (0 <= x < w and 0 <= y < h):
            raise ValueError('click outside image')
        v, u = np.mgrid[max(0,y-12):min(h,y+13), max(0,x-12):min(w,x+13)]
        valid = head.valid()[v,u] & ((u-x)**2 + (v-y)**2 <= 144)
        v, u = v[valid], u[valid]
        xyz = head.points(u,v)
        # Learn appearance from a visible patch near the mark. Suppress black
        # fingers, not tall objects. Freeze the reference to avoid template drift.
        colors = head.rgb[v,u]
        mask = (xyz[:,2] > table_z+.002) & (colors.max(axis=1) > 65)
        if mask.sum() < 10:
            raise ValueError('no tabletop target near click')
        self.seed = np.median(colors[mask],axis=0)
        self.center = np.median(xyz[mask],axis=0)
        self.table_z = table_z
        self.tick = self.last_seen = tick
        self.pending = None
        self.events = []
        self.state = 'marked'
        self.sources = ('head',)
        initial = self.candidate(head)
        if initial is None:
            raise ValueError('no coherent surface at mark')
        self.center = initial
        self.origin = self.center.copy()

    def candidate(self, view, *, with_points=False):
        # Project a search volume around the last world position. The crop
        # moves with the wrist. Positive range is along negative camera Z.
        x,y,z = (self.center-view.pose[:3,3]) @ view.pose[:3,:3]
        d = -z
        fx,fy,cx,cy = view.intrinsics
        gap = self.tick-self.last_seen
        radius = .10
        lateral = .095 if gap == 0 else min(.060, .040 + .004*gap)
        if d <= 0:
            return None
        half = max(fx,fy)*radius*(1+max(abs(x),abs(y))/d)/max(.001,d-radius)
        u0,v0 = cx+fx*x/d,cy-fy*y/d
        h,w = view.depth.shape
        l,r = max(0,int(u0-half)),min(w,int(u0+half)+1)
        t,b = max(0,int(v0-half)),min(h,int(v0+half)+1)
        if r<=l or b<=t:
            return None
        step = max(1,int(min(r-l,b-t)/200))
        depth = view.depth[t:b:step,l:r:step]
        rgb = view.rgb[t:b:step,l:r:step]
        valid = np.isfinite(depth) & (depth>0) & (np.abs(depth-d)<radius)
        v,u = np.where(valid)
        if len(u)<10:
            return None
        # Compare channel differences, allowing brightness changes and
        # low-saturation objects. Geometry and connected support decide identity.
        colors = rgb[v,u].astype(np.float32)
        delta = colors-self.seed.astype(np.float32)
        tolerance = min(65, max(9, np.ptp(self.seed)*.42))
        matched = (np.ptp(delta,axis=1)<=tolerance) & (abs(delta.mean(1))<85)
        v,u = v[matched],u[matched]
        pts = view.points(l+step*u,t+step*v)
        keep = (pts[:,2] > self.table_z+.001) & (np.linalg.norm(pts-self.center,axis=1)<radius)
        v,u,pts = v[keep],u[keep],pts[keep]
        if len(pts)<10:
            return None
        # Split at depth discontinuities even when adjacent regions have
        # identical colors. Label each connected island separately.
        surface = np.zeros(depth.shape,np.float32)
        surface[v,u] = depth[v,u]
        edges = np.zeros_like(surface,bool)
        for axis in (0,1):
            a,b2 = (surface[:-1],surface[1:]) if axis==0 else (surface[:,:-1],surface[:,1:])
            boundary = (a>0)&(b2>0)&(abs(a-b2)>.012)
            if axis==0:
                edges[1:] |= boundary
            else:
                edges[:,1:] |= boundary
        mask = ((surface>0)&~edges).astype(np.uint8)
        count,labels,stats,_ = cv2.connectedComponentsWithStats(mask,connectivity=8)
        ids = labels[v,u]
        options = []
        for label in np.flatnonzero(stats[1:,cv2.CC_STAT_AREA]>=10)+1:
            cloud = pts[ids==label]
            center = np.median(cloud,axis=0)
            distance = np.linalg.norm(center-self.center)
            if distance > radius*.94 or np.linalg.norm(center[:2]-self.center[:2])>lateral:
                continue
            cost = distance - .009*np.log(min(len(cloud),500))
            options.append((cost,center,cloud))
        if not options:
            return None
        options.sort(key=lambda item:item[0])
        if len(options)>1 and options[1][0]-options[0][0]<.006 and np.linalg.norm(
                options[1][1]-options[0][1])>.05:
            return None
        return options[0][1:] if with_points else options[0][1]

    def update(self, tick, views):
        if tick <= self.tick:
            raise ValueError('out of order frame')
        self.tick = tick
        segments = {k:p for k,v in views.items()
                    if (p := self.candidate(v,with_points=True)) is not None}
        self.clouds = {k:p[1] for k,p in segments.items()}
        hits = {k:p[0] for k,p in segments.items()}
        conflict = any(np.linalg.norm(a-b) > .06 or abs(a[2]-b[2]) > .02
                       for a,b in combinations(hits.values(),2))
        age = tick-self.last_seen
        if conflict or not hits:
            self.pending = None
            state = 'conflict' if conflict else 'occluded'
        else:
            center = np.mean(list(hits.values()),axis=0)
            if age > 10 and (self.pending is None or self.pending[0] != tick-1
                             or np.linalg.norm(center-self.pending[1]) > .025):
                self.pending = (tick,center)
                state = 'confirming'
            else:
                self.pending = None
                self.center = center
                self.last_seen = tick
                state = 'fused' if len(hits)>1 else 'single'
        sources = tuple(hits) if self.last_seen == tick else ()
        if (state,sources) != (self.state,self.sources):
            self.events.append((tick,state,sources))
        self.state,self.sources = state,sources
        return self.report()

    def report(self):
        age = self.tick-self.last_seen
        lift = None if age else round(float(self.center[2]-self.origin[2])*1000,2)
        xyz = np.rint(self.center*1000).astype(int).tolist()
        hint = f'last xyz {xyz}mm age {age} ticks | lift unknown' if age else (
            f'xyz {xyz}mm | surface rise {lift:+.0f}mm')
        return dict(tick=self.tick, frame='world', last_seen=self.last_seen,
                    xyz_mm=xyz, sources=self.sources, state=self.state, lift_mm=lift,
                    hint=f'{self.state} {hint}')
