"""Replay images causally. Open the simulator labels only after prediction."""
import json
import sys
from pathlib import Path
from adapter.rgbd import SurfaceTrack, View
import numpy as np


def predict(folder, mark):
    tracks = {}
    history = {k:[] for k in ('head','all','head_dropout','all_dropout')}
    for path in sorted(folder.glob('*.npz')):
        tick = int(path.stem)
        if tick < mark['frame']:
            continue
        with np.load(path) as f:
            views = {k:View(f[k],f[k+'_depth'],f[k+'_pose'],f[k+'_K'])
                     for k in ('head','left_wrist','right_wrist')}
        for mode, rows in history.items():
            if tick == mark['frame']:
                tracks[mode] = SurfaceTrack(tick,views['head'],mark['xy'])
                continue
            selected = {k:v for k,v in views.items() if k=='head' or mode.startswith('all')}
            if mode.endswith('dropout') and 155 <= tick <= 164:
                selected.pop('head')
            report = tracks[mode].update(tick,selected)
            if tick >= mark['step']:
                rows.append(report)
    if not history['all']:
        raise ValueError('no observations after the mark')
    return history


def score(rows, truth, start):
    valid = [r for r in rows if r['lift_mm'] is not None]
    def rise(t):
        return 1000*(truth[str(t)][2]-truth[str(start)][2])
    errors = [abs(r['lift_mm']-rise(r['tick'])) for r in valid]
    return dict(frames=len(rows), tracked=len(valid),
                wrist_only=sum('head' not in r['sources'] for r in valid),
                fused=sum(r['state']=='fused' for r in valid),
                mae_mm=round(float(np.mean(errors)),2) if valid else None,
                final_mm=rows[-1]['lift_mm'], truth_mm=round(rise(rows[-1]['tick']),2))


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    commands = json.loads(Path(__file__).with_name('fixtures').joinpath('pickup.json').read_text())
    mark = next(c for c in commands if c['name']=='move_xy')
    history = predict(folder,mark)
    (folder/'tracks.json').write_text(json.dumps(history))
    if (folder/'hints.json').exists():
        online = json.loads((folder/'hints.json').read_text())
        for row in history['all']:
            if online[str(row['tick'])] != json.loads(json.dumps(row)):
                raise ValueError(f"inline estimate differs at {row['tick']}")
        print('Inline estimates match replay')
    truth = json.loads((folder/'truth.json').read_text())
    for mode, rows in history.items():
        print(mode,score(rows,truth,mark['frame']))
        if mode.endswith('dropout'):
            window = [r for r in rows if 155 <= r['tick'] <= 164]
            if window:
                print('  during outage',score(window,truth,mark['frame']))
