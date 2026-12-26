"""Advisory object rise from a clicked RGB-D landmark, never from tool travel."""
from math import cos, isfinite, radians
from .fusion import EqualFusionTrack


class LiftEvidence:
    def __init__(self):
        self.streak = 0
        self.tick = None
        self.latest = None

    def update(self, row):
        tick = row['tick']
        if self.tick is None or tick != self.tick + 1:
            self.streak = 0
        self.tick = tick
        lift, margin = row['lift_mm'], row['margin_mm']
        q = row['rotation_xyzw']
        # Z component of the rotated world up vector. Yaw alone is harmless.
        upright = q is not None and 1 - 2*(q[0]**2 + q[1]**2) >= cos(radians(40))
        observed = (row['sources'] and lift is not None and margin is not None
                    and isfinite(lift) and isfinite(margin) and margin >= 0)
        reliable = (observed and len(row['sources']) >= 2 and upright
                    and row['center_lift_mm'] is not None)
        self.streak = self.streak + 1 if reliable and lift - margin >= 100 else 0
        if not observed:
            verdict = 'unknown'
            lift = margin = None
        elif not reliable:
            verdict = 'uncertain'
        elif self.streak >= 3:
            verdict = 'supported'
        elif lift + margin < 100:
            verdict = 'below'
        else:
            verdict = 'unconfirmed'
        self.latest = dict(tick=tick, lift_mm=lift, margin_mm=margin, verdict=verdict)
        return self.latest

    def hint(self):
        data = self.latest
        # Keep weak estimates for diagnostics only. The goal is not a reading.
        verdict = data['verdict'] if data else 'unknown'
        if verdict not in ('below', 'supported'):
            return f'lift {verdict}; verify 100mm before done'
        estimate = round(data['lift_mm'])
        if verdict == 'below':
            return f'lift ~{estimate}mm; if held lift to 100mm before done'
        return f"lift ~{estimate}mm margin {round(data['margin_mm'])}; 100mm supported"


class LiftTrack(EqualFusionTrack):
    def __init__(self, *args):
        super().__init__(*args)
        self.evidence = LiftEvidence()

    def update(self, tick, views):
        row = super().update(tick, views)
        row['advice'] = self.evidence.update(row)
        return row
