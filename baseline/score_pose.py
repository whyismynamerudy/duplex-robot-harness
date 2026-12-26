"""Compare surface and rigid tracking on identical frames of a fresh capture."""
import json
from pathlib import Path
import sys
import numpy as np
from scipy.spatial.transform import Rotation
from adapter.pose import PoseTrack
from adapter.rgbd import View


def predict(folder,mark,tracker=PoseTrack,save_map=None):
    rows = []
    track = None
    for path in sorted(folder.glob('*.npz')):
        tick = int(path.stem)
        if tick < mark['frame']:
            continue
        with np.load(path) as f:
            views = {k:View(f[k],f[k+'_depth'],f[k+'_pose'],f[k+'_K'])
                     for k in ('head','left_wrist','right_wrist')}
        if tick == mark['frame']:
            try:
                track = tracker(tick,views['head'],mark['xy'])
            except ValueError as exc:
                print('Rejected mark',exc)
                track = None
            continue
        row = track.update(tick,views) if track else dict(tick=tick,lift_mm=None,pose=None)
        if tick >= mark['step']:
            rows.append(row)
    if save_map and track is not None:
        track.model.save(save_map)
    return rows


def evaluate(rows,positions,quats,start):
    def orientation(t):
        return Rotation.from_quat(np.roll(quats[str(t)],-1))
    initial = orientation(start)
    errors = []
    available = []
    angles = []
    rises = []
    for row in rows:
        key = str(row['tick'])
        rise = 1000*(positions[key][2]-positions[str(start)][2])
        relative = orientation(key)*initial.inv()
        angles.append(np.degrees(relative.magnitude()))
        rises.append(rise)
        if row['lift_mm'] is not None:
            lift = row['pose']['lift_mm'] if row['pose'] else row['lift_mm']
            available.append((abs(row['lift_mm']-rise),abs(lift-rise)))
        if row['pose'] is None:
            continue
        pred = row['pose']
        err = Rotation.from_quat(pred['relative_xyzw'])*relative.inv()
        errors.append([abs(row['lift_mm']-rise),abs(pred['lift_mm']-rise),
                       np.degrees(err.magnitude()),angles[-1]])
    def avg(values):
        return round(float(np.mean(values)),2) if len(values) else None
    values = np.array(errors).reshape(-1,4)
    turning = values[values[:,3]>=15]
    fallback = np.array(available).reshape(-1,2)
    return dict(surface_all_mae_mm=avg(fallback[:,0]),pose_with_fallback_mae_mm=avg(fallback[:,1]),
                ticks=len(rows),surface_ticks=sum(r['lift_mm'] is not None for r in rows),
                pose_ticks=len(errors),surface_mae_mm=avg(values[:,0]),pose_mae_mm=avg(values[:,1]),
                angle_mae_deg=avg(values[:,2]),max_rotation_deg=round(float(max(angles)),2),
                rotated_ticks=int(sum(a>=15 for a in angles)),rotated_pose_ticks=len(turning),
                rotated_angle_mae_deg=avg(turning[:,2]),
                rotated_surface_mae_mm=avg(turning[:,0]),rotated_pose_mae_mm=avg(turning[:,1]),
                final_truth_mm=round(rises[-1],2),final_surface_mm=rows[-1]['lift_mm'],
                final_pose_mm=rows[-1]['pose']['lift_mm'] if rows[-1]['pose'] else None)


def run(folder):
    commands = json.loads((folder/'commands.json').read_text())
    mark = next(c for c in commands if c['name']=='move_xy')
    rows = predict(folder,mark)
    (folder/'pose_tracks.json').write_text(json.dumps(rows))
    truth = json.loads((folder/'truth.json').read_text())
    quats = json.loads((folder/'rotation_wxyz.json').read_text())
    if [r['tick'] for r in rows] != list(range(mark['step'],max(map(int,truth))+1)):
        raise ValueError('incomplete capture')
    hints = json.loads((folder/'hints.json').read_text())
    for r in rows:
        if hints.get(str(r['tick']),{}).get('lift_mm') != r['lift_mm']:
            raise ValueError('surface baseline changed')
    stats = evaluate(rows,truth,quats,mark['frame'])
    stats['variant'] = json.loads((folder/'variant.json').read_text())
    (folder/'pose_metrics.json').write_text(json.dumps(stats,indent=2))
    print(stats)


if __name__ == '__main__':
    run(Path(sys.argv[1]))
