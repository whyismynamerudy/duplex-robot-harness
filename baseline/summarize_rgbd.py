"""Aggregate an offline held-out batch after all five layouts have been scored."""
import json
import math
import sys
from pathlib import Path


def summarize(folder):
    metrics = json.loads((folder/'metrics.json').read_text())
    rows = json.loads((folder/'tracks.json').read_text())['all']
    truth = json.loads((folder/'truth.json').read_text())
    valid = [r for r in rows if r['lift_mm'] is not None]
    if len(valid) != metrics['all']['tracked']:
        raise ValueError('rescore this capture before summarizing')
    # This compares a point on the surface with an object origin, not a
    # corresponding landmark. Large separation is a diagnostic for drift.
    offsets = [math.dist(r['xyz_mm'][:2], [1000*x for x in truth[str(r['tick'])][:2]])
               for r in valid]
    commands = json.loads((folder/'commands.json').read_text())
    mark = next(c['frame'] for c in commands if c['name']=='move_xy')
    z0 = truth[str(mark)][2]
    errors = [abs(r['lift_mm']-1000*(truth[str(r['tick'])][2]-z0)) for r in valid]
    gaps = recoveries = 0
    for row in rows:
        if row['lift_mm'] is None:
            gaps += 1
        else:
            recoveries += int(gaps >= 10)
            gaps = 0
    return dict(layout=int(folder.name), **metrics['all'],
                within_10mm=sum(e <= 10 for e in errors),
                returns_after_10_unknowns=recoveries,
                head_tracked=metrics['head']['tracked'],
                masked_tracked=metrics['all_dropout'].get('window',{}).get('tracked'),
                masked_ticks=metrics['all_dropout'].get('window',{}).get('frames',0),
                max_xy_offset_mm=round(max(offsets),1) if offsets else None)


if __name__ == '__main__':
    root = Path(sys.argv[1])
    print(json.dumps([summarize(root/str(i)) for i in range(1,6)],indent=2))
