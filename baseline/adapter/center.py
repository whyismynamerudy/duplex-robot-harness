"""Estimate a geometric center in the object's original world frame."""
import numpy as np

from .split import SplitTrack


def geometric_center(points, table_z):
    """Midpoint of trimmed map bounds, assuming initial tabletop support."""
    if len(points) < 12 or not np.isfinite(points).all():
        return None
    low, high = np.quantile(points, [.05,.95], axis=0)
    if high[2] <= table_z:
        return None
    # The underside is usually invisible to all three cameras.
    low[2] = table_z
    return (low+high)/2


class CenterTrack(SplitTrack):
    def update(self,tick,views):
        # Freeze geometry before this observation can add any new voxels.
        origin = geometric_center(self.model.points(),self.table_z)
        row = super().update(tick,views)
        row['depth_lift_mm'] = row['lift_mm']
        row['center_mm'] = None
        row['anchor_mm'] = None
        row['anchor_lift_mm'] = None
        row['lift_source'] = 'depth' if row['lift_mm'] is not None else 'unknown'
        if row['rotation_xyzw'] is None or origin is None:
            return row
        # Compare the same material point in both frames. Revising the map's
        # center with the object stationary must not itself create a lift.
        center = self.rotation @ origin + self.translation
        lift = 1000*(center[2]-origin[2])
        anchor = self.rotation @ self.anchor + self.translation
        row.update(center_mm=(center*1000).round(2).tolist(),
                   anchor_mm=(anchor*1000).round(2).tolist(),
                   anchor_lift_mm=round(float(1000*(anchor[2]-self.anchor[2])),2),
                   lift_mm=round(float(lift),2),lift_source='center',
                   hint=f'estimated center lift {lift:+.0f}mm')
        return row
