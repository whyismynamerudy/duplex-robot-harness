"""One episode-local landmark, seeded by the policy's head-camera click."""
from collections import deque
import numpy as np
from .rgbd import SurfaceTrack, View


class Landmark:
    def __init__(self, lift=False):
        self.tracker = SurfaceTrack
        if lift:
            from .lift import LiftTrack
            self.tracker = LiftTrack
        self.lift = lift
        self.frames = deque(maxlen=16)
        self.track = None
        self.click = None
        self.events = []
        self.observed = self.visible = 0

    def mark(self, seq, xy):
        if self.track is not None:
            return
        self.click = tuple(xy)
        head = next((v for n,v in self.frames if n==seq),None)
        if head is None:
            return
        try:
            self.track = self.tracker(seq,head,self.click)
        except ValueError:
            return
        self.events.append(dict(mark=seq,px=list(xy)))
        self.frames.clear()

    def observe(self,seq,images,vision,cameras):
        def view(k):
            cam = cameras[k]
            depth = np.asarray(vision['cam_'+k]['depth']).squeeze()
            if depth.shape != images[k].shape[:2]:
                raise ValueError('unaligned depth')
            return View(images[k],depth,cam.pose,[cam.fx,cam.fy,cam.cx,cam.cy])
        if not self.track:
            head = view('head')
            head.rgb,head.depth = head.rgb.copy(),head.depth.copy()
            self.frames.append((seq,head))
            return
        if seq <= self.track.tick:
            return
        self.track.update(seq,{k:view(k) for k in cameras})
        self.observed += 1
        self.visible += int(bool(self.track.sources))

    def hint(self):
        if not self.click:
            return 'memory: first head click marks a patch'
        if not self.track:
            return 'memory: last click px %d,%d untracked'%self.click
        m = self.track
        xyz = ','.join(map(str,np.rint(m.center*1000).astype(int)))
        age = m.tick-m.last_seen
        if self.lift:
            data = m.evidence.latest
            if age:
                position = f'lost {age}t'
            elif not data or data['verdict'] not in ('below', 'supported'):
                position = 'xy ' + xyz.rsplit(',', 1)[0]
            else:
                position = f'xyz {xyz}'
            return f'memory: {m.evidence.hint()} | {position}'
        if age:
            return f'memory: lost {age} ticks; last xyz mm {xyz}'
        moved = np.linalg.norm(m.center-m.origin)>.015
        return f'memory: patch {"moved" if moved else "seen"} xyz mm {xyz}'

    def summary(self):
        return dict(mark=self.events, observed=self.observed,visible=self.visible,
                    changes=self.track.events if self.track else [])
