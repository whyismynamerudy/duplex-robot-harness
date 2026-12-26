"""Compare changing the reference point with both previous lift methods."""
import json
from pathlib import Path
import sys
import numpy as np

from adapter.center import CenterTrack
from score_pose import predict


def compare(rows, baseline, truth, mark):
    expected = list(range(mark['step'],max(map(int,truth))+1))
    if not expected or any([r['tick'] for r in sequence] != expected for sequence in (rows,baseline)):
        raise ValueError('incomplete capture')
    errors = []
    positions = []
    high = np.zeros(3,dtype=int)
    missed = np.zeros(3,dtype=int)
    for row,prior in zip(rows,baseline):
        if (row.get('rotation_xyzw') != prior.get('rotation_xyzw')
                or row.get('depth_lift_mm') != prior['lift_mm']
                or (row['lift_mm'] is None) != (prior['lift_mm'] is None)):
            raise ValueError(f"tracking changed at {row['tick']}")
        if row['lift_mm'] is None:
            continue
        xyz = np.array(truth[str(row['tick'])])*1000
        target = xyz[2]-1000*truth[str(mark['frame'])][2]
        anchor = row['anchor_lift_mm']
        estimates = np.array([prior['lift_mm'],prior['lift_mm'] if anchor is None else anchor,
                              row['lift_mm']])
        errors.append(abs(estimates-target))
        high += (estimates>=100)&(target<100)
        missed += (estimates<100)&(target>=100)
        if row['center_mm'] is not None:
            positions.append([np.linalg.norm(xyz-row[k]) for k in ('anchor_mm','center_mm')])
    def fields(values):
        return dict(zip(('depth','anchor','center'),values))
    distances = np.mean(positions,axis=0).round(3).tolist() if positions else [None,None]
    return dict(ticks=len(rows),available=len(errors),center_ticks=len(positions),
                mae_mm=fields(np.mean(errors,axis=0).round(4).tolist()) if errors else None,
                mean_origin_distance_mm=dict(zip(('anchor','center'),distances)),
                false_high=fields(high.tolist()),missed_high=fields(missed.tolist()))


def run(folder):
    commands = json.loads((folder/'commands.json').read_text())
    mark = next(c for c in commands if c['name']=='move_xy')
    rows = predict(folder,mark,CenterTrack)
    output = folder/'center'
    output.mkdir(exist_ok=True)
    (output/'tracks.json').write_text(json.dumps(rows))
    result = compare(rows,json.loads((folder/'split/tracks.json').read_text()),
                     json.loads((folder/'truth.json').read_text()),mark)
    result['layout'] = folder.name
    (output/'metrics.json').write_text(json.dumps(result,indent=2))
    print(result)


if __name__ == '__main__':
    run(Path(sys.argv[1]))
