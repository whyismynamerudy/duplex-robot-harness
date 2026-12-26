"""Paired comparison against the original map estimator on identical frames."""
import json
from pathlib import Path
import sys
import numpy as np
from scipy.spatial.transform import Rotation

from adapter.split import SplitTrack
from adapter.object_map import MapTrack
from score_pose import predict


def compare(old,new,truth,quats,start):
    expected = list(range(old[0]['tick'],max(map(int,truth))+1))
    if any([r['tick'] for r in rows]!=expected for rows in (old,new)):
        raise ValueError('incomplete replay')
    paired, available = [], []
    high = [0,0]
    missed = [0,0]
    def rotation(tick):
        return Rotation.from_quat(np.roll(quats[str(tick)],-1))
    initial = rotation(start) if quats else None
    for a,b in zip(old,new):
        pose = a['pose']
        q = pose['relative_xyzw'] if pose else None
        if b.get('rotation_xyzw') != q:
            raise ValueError(f"rotation changed at {a['tick']}")
        tick = a['tick']
        rise = 1000*(truth[str(tick)][2]-truth[str(start)][2])
        prev = pose['lift_mm'] if pose else a['lift_mm']
        lift = b['lift_mm']
        if (prev is None) != (lift is None):
            raise ValueError('lift availability changed')
        if prev is None:
            continue
        for i,value in enumerate((prev,lift)):
            high[i] += int(value>=100 and rise<100)
            missed[i] += int(value<100 and rise>=100)
        delta = rotation(tick)*initial.inv() if quats else None
        errors = (abs(prev-rise),abs(lift-rise),np.degrees(delta.magnitude()) if delta is not None else np.nan)
        available.append(errors)
        if pose:
            paired.append(errors)

    def metrics(values):
        data = np.array(values).reshape(-1,3)
        def avg(v):
            return round(float(v.mean()),3) if len(v) else None
        turned = data[data[:,2]>=15]
        return dict(ticks=len(data),previous_mm=avg(data[:,0]),split_mm=avg(data[:,1]),
                    rotated_ticks=len(turned) if quats else None,rotated_previous_mm=avg(turned[:,0]),
                    rotated_split_mm=avg(turned[:,1]))
    return dict(ticks=len(old),map_pose=metrics(paired),with_surface_fallback=metrics(available),
                false_high_ticks=high,missed_high_ticks=missed)


def run(folder):
    commands = json.loads((folder/'commands.json').read_text())
    mark = next(c for c in commands if c['name']=='move_xy')
    old = predict(folder,mark,MapTrack)
    new = predict(folder,mark,SplitTrack)
    if not old or old[0]['tick']!=mark['step']:
        raise ValueError('missing start of replay')
    out = folder/'split'
    out.mkdir(exist_ok=True)
    (out/'tracks.json').write_text(json.dumps(new))
    labels = folder/'rotation_wxyz.json'
    result = compare(old,new,json.loads((folder/'truth.json').read_text()),
                     json.loads(labels.read_text()) if labels.exists() else None,mark['frame'])
    result['layout'] = folder.name
    (out/'metrics.json').write_text(json.dumps(result,indent=2))
    print(folder.name,result)


if __name__ == '__main__':
    run(Path(sys.argv[1]))
