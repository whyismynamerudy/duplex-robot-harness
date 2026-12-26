"""One clicked, colored surface per track. Inputs are calibrated images only."""
from dataclasses import dataclass
from itertools import combinations
import numpy as np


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
        # Ignore bare table and the passing arm for this low-profile pickup.
        mask = (xyz[:,2] > table_z+.002) & (xyz[:,2] < table_z+.045)
        if mask.sum() < 10:
            raise ValueError('no tabletop target near click')
        seed = np.median(head.rgb[v[mask],u[mask]], axis=0)
        self.high, self.low = int(seed.argmax()), int(seed.argmin())
        if np.ptp(seed) < 10:
            raise ValueError('insufficient target chroma')
        self.color = (seed-seed.min()) / np.ptp(seed)
        self.center = np.median(xyz[mask], axis=0)
        self.origin = self.center.copy()
        self.tick = self.last_seen = tick
        self.events = []
        self.state = 'marked'
        self.sources = ('head',)
        self.table_z = table_z

    def candidate(self, view):
        # Compare chroma independent of brightness. Subsample dense wrist views.
        rgb = view.rgb
        hi = rgb[:,:,self.high].astype(np.int16)
        contrast = hi - rgb[:,:,self.low]
        v,u = np.where(view.valid() & (hi > 80) & (contrast >= 9))
        if len(u) > 20000:
            u,v = u[::4],v[::4]
        colors = rgb[v,u].astype(float)
        scaled = (colors-colors[:,self.low,None])/contrast[v,u,None]
        match = (np.abs(scaled-self.color) < .32).all(axis=1)
        pts = view.points(u[match],v[match])
        near = np.linalg.norm(pts-self.center,axis=1) < .095
        pts = pts[near & (pts[:,2] > self.table_z+.001)]
        if len(pts) < 10:
            return None
        center = np.median(pts,axis=0)
        # Reject sparse support and medians in the gap between disjoint patches.
        if (np.linalg.norm(pts-center,axis=1) < .035).sum() < max(10,len(pts)*.3):
            return None
        return center

    def update(self, tick, views):
        if tick <= self.tick:
            raise ValueError('out of order frame')
        self.tick = tick
        hits = {k:p for k,v in views.items() if (p := self.candidate(v)) is not None}
        conflict = any(np.linalg.norm(a-b) > .06 or abs(a[2]-b[2]) > .02
                       for a,b in combinations(hits.values(),2))
        age = tick-self.last_seen
        if age > 10:
            state = 'expired'
        elif conflict:
            state = 'conflict'
        elif not hits:
            state = 'occluded'
        else:
            # One vote per camera regardless of pixel count or magnification.
            self.center = np.mean(list(hits.values()),axis=0)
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
