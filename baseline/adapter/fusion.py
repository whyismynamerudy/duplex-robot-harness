"""Offline fusion of two correlated height estimates. Scores are heuristic."""
import numpy as np
from .center import CenterTrack


def fuse(depth, center, shifts, residual, support):
    """Combine visible and mapped height, with all distances in millimetres."""
    if depth is None:
        return dict(lift_mm=None, center_weight=None, margin_mm=None, above_100=None)
    # The spread of the matched height percentiles measures profile change.
    # Each camera gets five votes irrespective of point density.
    spread = float(np.median(np.abs(shifts-depth)))
    disagreement = float(np.ptp(np.median(shifts,axis=1)))
    depth_scale = np.hypot(2 + (2 if len(shifts)==1 else 0), 1.48*spread + disagreement/2)
    weight = 0.
    estimate = depth
    margin = depth_scale
    if center is not None and residual is not None:
        # Sparse multi-view support and poor registration reduce map weight.
        center_scale = np.hypot(2 + 4*(1-support),residual)
        weight = depth_scale**2/(depth_scale**2 + center_scale**2)
        estimate = depth + weight*(center-depth)
        # The two estimates share the same segmentation. Do not assume
        # independent noise or reduce the margin below both input scales.
        margin = (1-weight)*depth_scale + weight*center_scale + abs(center-depth)/2
    margin = round(float(max(3.,margin)),3)
    estimate = round(float(estimate),2)
    return dict(lift_mm=estimate,center_weight=round(float(weight),4),
                margin_mm=margin,above_100=estimate-margin>=100)


def equal_blend(row):
    """Keep the original uncertainty margin, change only the point estimate."""
    depth,center = row['depth_lift_mm'],row['center_lift_mm']
    if depth is None:
        return
    row['weighted_mm'] = row['lift_mm']
    row['lift_mm'] = (depth+center)/2 if center is not None else depth
    row['center_weight'] = .5 if center is not None else 0.
    row['above_100'] = row['lift_mm']-row['margin_mm'] >= 100


class FusionTrack(CenterTrack):
    equal = False

    def update(self,tick,views):
        cells = self.model.cells
        support = sum(c[3].bit_count()>1 for c in cells.values())/max(1,len(cells))
        row = super().update(tick,views)
        center = row['lift_mm'] if row['lift_source']=='center' else None
        shifts = np.array([1000*(self.vertical.heights(self.clouds[k])-self.vertical.profile)
                           for k in self.sources]) if self.vertical else None
        row['center_lift_mm'] = center
        row.update(fuse(row['depth_lift_mm'],center,shifts,row['residual_mm'],support))
        if self.equal:
            equal_blend(row)
        if row['lift_mm'] is not None:
            row['lift_source'] = 'fusion' if center is not None else 'depth'
            verdict = '100mm supported' if row['above_100'] else '100mm unconfirmed'
            row['hint'] = f"lift {row['lift_mm']:+.1f}mm | margin {row['margin_mm']:.1f}mm | {verdict}"
        return row


class EqualFusionTrack(FusionTrack):
    equal = True
