"""Score fresh, scripted pickup attempts after checking the inline predictions."""
import json
from pathlib import Path
import sys
import numpy as np

from adapter.fusion import EqualFusionTrack
from score_pose import predict


def score(rows, truth, start):
    errors = []
    calls = {name:dict(correct=0, false_high=0, missed=0, first_tick=None)
             for name in ('raw','guarded')}
    high = unseen = 0
    rises = []
    first_high = None
    for row in rows:
        tick = row['tick']
        rise = 1000*(truth[str(tick)][2]-truth[str(start)][2])
        rises.append(rise)
        reached = rise >= 100
        high += int(reached)
        if reached and first_high is None:
            first_high = tick
        if row['lift_mm'] is None:
            unseen += int(reached)
            continue
        errors.append(abs(np.array([row['depth_lift_mm'],row['weighted_mm'],row['lift_mm']])-rise))
        for name,decision in [('raw',row['lift_mm']>=100),('guarded',row['above_100'])]:
            stats = calls[name]
            if decision and stats['first_tick'] is None:
                stats['first_tick'] = tick
            stats['correct'] += int(decision and reached)
            stats['false_high'] += int(decision and not reached)
            stats['missed'] += int(not decision and reached)
    mae = dict(zip(('depth','weighted','equal'),np.mean(errors,axis=0).round(4).tolist())) if errors else None
    return dict(ticks=len(rows),observed=len(errors),mae_mm=mae,
                first_high=first_high,high_ticks=high,unknown_high=unseen,
                peak_mm=round(max(rises),2),final_mm=round(rises[-1],2),
                hold_high=sum(x>=100 for x in rises[-20:]),
                hold_confirmed=sum(r.get('above_100') is True for r in rows[-20:]),**calls)


def run(folder):
    commands = json.loads((folder/'commands.json').read_text())
    mark = next(c for c in commands if c['name']=='move_xy')
    rows = predict(folder,mark,EqualFusionTrack)
    inline = json.loads((folder/'hints.json').read_text())
    for r in rows:
        actual = inline.get(str(r['tick']),{})
        if any(actual.get(k)!=r.get(k) for k in ('lift_mm','above_100','margin_mm','weighted_mm')):
            raise ValueError(f"replay mismatch at {r['tick']}")
    truth = json.loads((folder/'truth.json').read_text())
    if not rows or [r['tick'] for r in rows]!=list(range(mark['step'],max(map(int,truth))+1)):
        raise ValueError('incomplete recording')
    actions = json.loads((folder/'actions.json').read_text())
    if actions[-1]['action']!='done' or actions[-1]['step']!=rows[-1]['tick']:
        raise ValueError('script did not finish')
    result = score(rows,truth,mark['frame'])
    result['last_motion'] = {k:actions[-2][k] for k in ('action','step','status')}
    result['last_estimate_mm'] = rows[-1]['lift_mm']
    result['last_margin_mm'] = rows[-1].get('margin_mm')
    result['variant'] = json.loads((folder/'variant.json').read_text())
    (folder/'pickup_metrics.json').write_text(json.dumps(result,indent=2))
    print(folder.name,result,flush=True)


if __name__ == '__main__':
    run(Path(sys.argv[1]))
