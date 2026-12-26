"""Episode-local evidence for a fixed RGB head camera and two grippers.

The agent supplies its own visual landmark via the first move_xy. No scene
objects, rewards, depth, or layout-specific coordinates are available here.
"""
from collections import OrderedDict
from dataclasses import dataclass
import math

import cv2
import numpy as np


@dataclass(frozen=True)
class Point:
    xy: tuple
    seq: int
    stamp: float
    score: float
    frame: str = 'head_px'


class SpatialMemory:
    radius = 18
    max_age = 1.8
    fresh = 0.45

    def __init__(self):
        self.frames = OrderedDict()
        self.origin = self.last = self.candidate = self.patch = None
        self.visible = False
        self.seq, self.stamp = -1, -1
        self.events = []
        self.grasps = {}

    def event(self, kind, **fields):
        self.events.append(dict(seq=self.seq, stamp=self.stamp, kind=kind, **fields))

    def mark(self, seq, xy, now):
        """Bind to the pixels that prompted the action, never a later frame."""
        if seq not in self.frames:
            return False
        stamp, im, rgb = self.frames[seq]
        x, y = xy
        r = self.radius
        if not (0 <= now-stamp <= self.max_age and
                r <= x < im.shape[1]-r and r <= y < im.shape[0]-r):
            return False
        patch = im[y-r:y+r+1, x-r:x+r+1]
        if patch.std() < 10:
            return False
        self.patch = patch.copy()
        self.reference = rgb[y-r:y+r+1,x-r:x+r+1].copy()
        self.origin = self.last = Point((x, y), seq, stamp, 1.0)
        self.candidate = None
        self.visible = False
        self.event('marked', source=seq, source_stamp=stamp, xy=[x,y], frame='head_px')
        return True

    def observe(self, seq, stamp, rgb):
        if seq <= self.seq or stamp <= self.stamp or not math.isfinite(stamp):
            return
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        if self.frames and gray.shape != self.frames[self.seq][1].shape:
            raise ValueError('Head camera resolution changed within episode')
        self.seq, self.stamp = seq, stamp
        self.frames[seq] = stamp, gray, rgb.copy()
        while len(self.frames) > 48 or stamp-next(iter(self.frames.values()))[0] > self.max_age:
            self.frames.popitem(last=False)
        if self.patch is None:
            return
        # Frozen template permits recall after occlusion without learning the occluder.
        x, y = self.last.xy
        left, top = max(0,x-120), max(0,y-120)
        area = gray[top:y+121,left:x+121]
        scores = cv2.matchTemplate(area, self.patch, cv2.TM_CCOEFF_NORMED)
        _, score, _, (u,v) = cv2.minMaxLoc(scores)
        r = self.radius
        scores[max(0,v-r):v+r+1, max(0,u-r):u+r+1] = -1
        match = Point((left+u+r,top+v+r), seq, stamp, score)
        region = rgb[top+v:top+v+2*r+1,left+u:left+u+2*r+1]
        color_error = max(cv2.mean(cv2.absdiff(region,self.reference))[:3])
        ambiguous = color_error > 30 or score < .78 or score-cv2.minMaxLoc(scores)[1] < .08
        previous = self.candidate
        self.candidate = None if ambiguous else match
        stable = (not ambiguous and previous is not None
                  and stamp-previous.stamp <= self.fresh
                  and math.dist(previous.xy, match.xy) <= 10)
        if not stable:
            if self.visible:
                self.event('lost', last=self.last.xy)
            self.visible = False
            return
        if not self.visible:
            self.event('confirmed' if self.last == self.origin else 'reacquired',
                       xy=match.xy, score=round(score,3))
        if math.dist(self.last.xy, match.xy) > 10:
            self.event('moved', old=self.last.xy, xy=match.xy)
        self.visible, self.last = True, match

    def current(self, now):
        if self.visible and 0 <= now-self.last.stamp <= self.fresh:
            return self.last

    def grip(self, arm, z_mm, carrying):
        """Keep the first tool height during a continuous inferred grasp."""
        if not carrying or not math.isfinite(z_mm):
            if self.grasps.pop(arm, None) is not None:
                self.event('grasp ended', arm=arm)
            return None
        if arm not in self.grasps:
            self.grasps[arm] = z_mm
            self.event('grasp inferred', arm=arm, z_mm=z_mm, frame='world')
        return round(z_mm-self.grasps[arm])

    def hint(self, now):
        if self.origin is None:
            return 'no mark'
        if point := self.current(now):
            dx,dy = (x-y for x,y in zip(point.xy, self.origin.xy))
            return f'px {point.xy[0]},{point.xy[1]} d{dx:+},{dy:+}'
        age = max(0, now-self.last.stamp)
        return f'lost {self.last.xy[0]},{self.last.xy[1]} {age:.1f}s'
