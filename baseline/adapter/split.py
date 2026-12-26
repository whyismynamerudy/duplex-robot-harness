"""Independent vertical translation and map-based orientation for offline replay."""
import numpy as np

from .object_map import MapTrack


class VerticalShift:
    """Robust 1D translation of a visible surface in world metres."""

    def __init__(self, reference):
        self.profile = self.heights(reference)

    @staticmethod
    def heights(points):
        # Ignore extreme depths at segment boundaries. Equal quantile weights
        # prevent one dense wrist view from dominating the result.
        return np.quantile(points[:,2], [.1,.25,.5,.75,.9])

    def measure(self, clouds):
        if not clouds:
            return None
        shifts = np.array([self.heights(points)-self.profile for points in clouds])
        return round(float(1000*np.median(shifts)),2)


class SplitTrack(MapTrack):
    """Share segmentation only. Vertical estimates never feed registration."""
    def __init__(self,tick,head,xy,table_z=.765):
        super().__init__(tick,head,xy,table_z)
        self.vertical = VerticalShift(self.reference) if len(self.reference) else None

    def update(self,tick,views):
        row = super().update(tick,views)
        clouds = [self.clouds[key] for key in self.sources]
        lift = self.vertical.measure(clouds) if self.vertical else None
        pose = row.pop('pose')
        row['residual_mm'] = pose['residual_mm'] if pose else None
        row['rotation_xyzw'] = pose['relative_xyzw'] if pose else None
        row['surface_mm'] = row['lift_mm']
        row['lift_mm'] = lift
        row['hint'] = ('lift unknown' if lift is None else f'estimated lift {lift:+.0f}mm')
        if pose is None:
            row['hint'] += ' | rotation unknown'
        return row
