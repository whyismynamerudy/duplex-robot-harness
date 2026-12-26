"""Paired evaluation of fixed and persistent object geometry."""
import json
from pathlib import Path
import sys

from adapter.object_map import MapTrack, ObjectMap
from score_pose import evaluate, predict


class FrozenMapTrack(MapTrack):
    """Keep the same registration and motion gates, disable geometry writes."""
    learn = False


def run(folder):
    commands = json.loads((folder/'commands.json').read_text())
    mark = next(c for c in commands if c['name']=='move_xy')
    fixed = predict(folder,mark)
    output = folder/'mapping'
    output.mkdir(exist_ok=True)
    path = output/'object_map.npz'
    frozen = predict(folder,mark,FrozenMapTrack)
    mapped = predict(folder,mark,MapTrack,path)
    (output/'map_tracks.json').write_text(json.dumps(mapped))
    # Never provide the evaluator poses to either tracker.
    truth = json.loads((folder/'truth.json').read_text())
    quats = json.loads((folder/'rotation_wxyz.json').read_text())
    expected = list(range(mark['step'],max(map(int,truth))+1))
    if not expected or any([r['tick'] for r in rows]!=expected for rows in (fixed,frozen,mapped)):
        raise ValueError('incomplete capture')
    if any(a['lift_mm']!=b['lift_mm'] for a,b in zip(fixed,mapped)):
        raise ValueError('segmentation changed')
    def score(rows):
        return evaluate(rows,truth,quats,mark['frame'])
    paired = [(a,b) for a,b in zip(fixed,mapped) if a['pose'] and b['pose']]
    stats = dict(layout=folder.name,fixed=score(fixed),mapped=score(mapped),frozen=score(frozen),
                 paired_ticks=len(paired),map_fits=sum(r['pose'] is not None and
                 r['pose']['method']=='map' for r in mapped))
    for key,rows in zip(('fixed_common','mapped_common'),zip(*paired)):
        result = score(rows)
        stats[key] = {k:result[k] for k in ('pose_mae_mm','angle_mae_deg','rotated_pose_ticks',
                                             'rotated_angle_mae_deg','rotated_pose_mae_mm')}
    matched = [(a,b) for a,b in zip(frozen,mapped) if a['pose'] and b['pose']]
    stats['control_ticks'] = len(matched)
    for key,rows in zip(('frozen_control','mapped_control'),zip(*matched)):
        result = score(rows)
        stats[key] = {k:result[k] for k in ('pose_mae_mm','angle_mae_deg','rotated_pose_ticks',
                                             'rotated_angle_mae_deg','rotated_pose_mae_mm')}
    if any('voxels' in row for row in mapped):
        model = ObjectMap.load(path)
        stats.update(seed_voxels=model.seed_count,voxels=len(model.cells),
                     multi_camera_voxels=sum(c[3].bit_count()>1 for c in model.cells.values()))
    (output/'map_metrics.json').write_text(json.dumps(stats,indent=2))
    print(folder.name,stats['paired_ticks'],stats['map_fits'],stats.get('voxels'))


if __name__ == '__main__':
    run(Path(sys.argv[1]))
