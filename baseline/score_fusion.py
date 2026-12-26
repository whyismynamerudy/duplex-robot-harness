"""Replay without labels, then compare identical ticks with stored estimates."""
import json
from pathlib import Path
import sys
import numpy as np
from adapter.fusion import FusionTrack
from score_pose import predict


def compare(rows, prior, truth, mark):
    expected = list(range(mark['step'],max(map(int,truth))+1))
    if not expected or any([r['tick'] for r in seq]!=expected for seq in (rows,prior)):
        raise ValueError('incomplete capture')
    errors, weights = [], []
    names = ['depth','center','equal','fusion','guarded','equal_guarded']
    false_high = np.zeros(len(names),int)
    missed = np.zeros(len(names),int)
    true_high = unknown_high = 0
    for row,old in zip(rows,prior):
        target = 1000*(truth[str(row['tick'])][2]-truth[str(mark['frame'])][2])
        depth = row.get('depth_lift_mm')
        center = row.get('center_lift_mm')
        if (row.get('rotation_xyzw')!=old.get('rotation_xyzw') or
            depth!=old.get('depth_lift_mm') or
            center!=(old['lift_mm'] if old.get('lift_source')=='center' else None) or
            (row['lift_mm'] is None)!=(old['lift_mm'] is None)):
            raise ValueError(f"input mismatch at tick {row['tick']}")
        if row['lift_mm'] is None:
            unknown_high += int(target>=100)
            continue
        if center is not None:
            weights.append(row['center_weight'])
        else:
            center = depth
        values = np.array([depth,center,(depth+center)/2,row['lift_mm']])
        errors.append(abs(values-target))
        calls = np.append(values>=100,[row['above_100'],values[2]-row['margin_mm']>=100])
        false_high += calls & (target<100)
        missed += ~calls & (target>=100)
        true_high += int(target>=100)
    def fields(values):
        return dict(zip(names,values.tolist()))
    return dict(ticks=len(rows),available=len(errors),both=len(weights),
                mean_center_weight=round(float(np.mean(weights)),4) if weights else None,
                mae_mm=fields(np.mean(errors,axis=0).round(5)) if errors else None,
                observable_high=true_high,unknown_high=unknown_high,
                false_high=fields(false_high),missed_high=fields(missed))


def run(folder):
    commands = json.loads((folder/'commands.json').read_text())
    mark = next(c for c in commands if c['name']=='move_xy')
    rows = predict(folder,mark,FusionTrack)
    out = folder/'fusion'
    out.mkdir(exist_ok=True)
    (out/'tracks.json').write_text(json.dumps(rows))
    stats = compare(rows,json.loads((folder/'center/tracks.json').read_text()),
                    json.loads((folder/'truth.json').read_text()),mark)
    stats['layout'] = folder.name
    (out/'metrics.json').write_text(json.dumps(stats,indent=2))
    print(stats)


if __name__ == '__main__':
    run(Path(sys.argv[1]))
