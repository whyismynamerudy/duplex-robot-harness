"""Relative rigid pose from calibrated RGB-D segments. No object models."""
import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from .rgbd import SurfaceTrack


def rigid_fit(source, target):
    """Least-squares world transform for paired 3D points, excluding reflections."""
    a, b = source.mean(0), target.mean(0)
    u, s, vt = np.linalg.svd((source-a).T @ (target-b))
    if s[1] < 1e-10:
        raise ValueError('collinear correspondences')
    if np.linalg.det(vt.T @ u.T) < 0:
        vt[-1] *= -1
    rotation = vt.T @ u.T
    return rotation, b - rotation @ a


def sample(points):
    # Equalize density across wrist and head images.
    _, indices = np.unique(np.floor(points/.003).astype(int),axis=0,return_index=True)
    return points[indices[::max(1,len(indices)//600)]]


def align(reference, observed, rotation, translation):
    """Trimmed iterative closest points with a fixed source and two starts."""
    if min(len(reference),len(observed)) < 12:
        return None
    tree = cKDTree(observed)
    best = None
    recentered = np.median(observed,axis=0) - rotation @ np.median(reference,axis=0)
    for start in (translation,recentered):
        r,t = rotation,start
        for _ in range(18):
            moved = reference @ r.T + t
            dist, idx = tree.query(moved)
            keep = dist <= min(.035, max(.004, np.quantile(dist,.8)))
            if keep.sum()<10 or len(np.unique(idx[keep]))<8:
                break
            try:
                new_r,new_t = rigid_fit(reference[keep],observed[idx[keep]])
            except ValueError:
                break
            change = np.linalg.norm((new_r-r) @ reference.mean(0) + new_t-t)
            angular = np.linalg.norm(new_r-r)
            r,t = new_r,new_t
            if change<.0001 and angular<.002:
                break
        moved = reference @ r.T + t
        dist,idx = tree.query(moved)
        inliers = dist < .008
        if inliers.mean()<.45 or len(np.unique(idx[inliers]))<10:
            continue
        if np.linalg.svd(moved[inliers]-moved[inliers].mean(0),compute_uv=False)[1] < .012:
            continue
        reverse = cKDTree(moved).query(observed)[0]
        residual = (np.minimum(dist,.02).mean()+np.minimum(reverse,.02).mean())/2
        if residual>.009 or (best is not None and residual>=best[0]):
            continue
        best = residual,r,t
    return best


class PoseTrack(SurfaceTrack):
    """Estimate translation of an interior anchor and rotation since the mark."""
    def __init__(self,tick,head,xy,table_z=.765):
        super().__init__(tick,head,xy,table_z)
        segment = self.candidate(head,with_points=True)
        self.reference = sample(segment[1]) if segment else np.empty((0,3))
        self.anchor = self.origin.copy()
        if len(self.reference):
            # Initial object assumed to rest on the table. The mark observes
            # its surface, so use mid-height as a proxy for its interior.
            self.anchor[2] = (np.quantile(self.reference[:,2],.95)+table_z)/2
        self.rotation = np.eye(3)
        self.translation = np.zeros(3)

    def register(self,observed):
        return align(self.reference,observed,self.rotation,self.translation)

    def update(self,tick,views):
        row = super().update(tick,views)
        row['pose'] = None
        if not self.sources:
            return row
        observed = sample(np.vstack([self.clouds[k] for k in self.sources]))
        fit = self.register(observed)
        if fit is None:
            return row
        residual,r,t = fit
        current = r @ self.anchor + t
        if np.linalg.norm(current-self.center) > .10:
            return row
        self.rotation,self.translation = r,t
        lift = float(1000*(current[2]-self.anchor[2]))
        row['pose'] = dict(world_mm=(current*1000).round(2).tolist(),
                           relative_xyzw=Rotation.from_matrix(r).as_quat().tolist(),
                           residual_mm=round(1000*residual,3), lift_mm=round(lift,2))
        row['hint'] = f'pose rise {lift:+.0f}mm | {row["hint"]}'
        return row
