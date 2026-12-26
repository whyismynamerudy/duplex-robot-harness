"""Replay images causally. Open the simulator labels only after prediction."""
import json
import sys
from pathlib import Path
from adapter.rgbd import SurfaceTrack, View
import numpy as np


def predict(folder, mark, outage=155):
    tracks = {}
    history = {k:[] for k in ('head','all','head_dropout','all_dropout')}
    rejected = False
    for path in sorted(folder.glob('*.npz')):
        tick = int(path.stem)
        if tick < mark['frame']:
            continue
        if rejected:
            if tick >= mark['step']:
                for rows in history.values():
                    rows.append(dict(tick=tick,state='unmarked',sources=[],lift_mm=None))
            continue
        with np.load(path) as f:
            views = {k:View(f[k],f[k+'_depth'],f[k+'_pose'],f[k+'_K'])
                     for k in ('head','left_wrist','right_wrist')}
        if tick == mark['frame']:
            try:
                tracks = {k:SurfaceTrack(tick,views['head'],mark['xy']) for k in history}
            except ValueError as exc:
                print('Mark rejected', exc)
                rejected = True
            continue
        for mode, rows in history.items():
            selected = {k:v for k,v in views.items() if k=='head' or mode.startswith('all')}
            if mode.endswith('dropout') and outage <= tick < outage+10:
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
                last_valid=valid[-1]['tick'] if valid else None,
                peak_truth_mm=round(max(rise(r['tick']) for r in rows),2),
                peak_estimate_mm=max((r['lift_mm'] for r in valid), default=None),
                false_high_ticks=sum(r['lift_mm'] >= 100 and rise(r['tick']) < 100 for r in valid),
                unknown_ticks=len(rows)-len(valid),
                mark_rejected=rows[0]['state']=='unmarked',
                wrist_only=sum('head' not in r['sources'] for r in valid),
                fused=sum(r['state']=='fused' for r in valid),
                mae_mm=round(float(np.mean(errors)),2) if valid else None,
                final_mm=rows[-1]['lift_mm'], truth_mm=round(rise(rows[-1]['tick']),2))


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    commands_file = folder / 'commands.json'
    fixture = Path(__file__).with_name('fixtures') / 'pickup.json'
    if not commands_file.exists():
        commands_file = fixture
    commands = json.loads(commands_file.read_text())
    mark = next(c for c in commands if c['name']=='move_xy')
    outage = 155  # Original scissors control
    if commands_file != fixture and commands != json.loads(fixture.read_text()):
        closed = next(c['step'] for c in commands if c['name']=='close')
        outage = next(c['step'] for c in commands if c['step']>closed
                      and c['name']=='move_z' and c['mm']>0)
    history = predict(folder,mark,outage)
    (folder/'tracks.json').write_text(json.dumps(history))
    if (folder/'hints.json').exists():
        online = json.loads((folder/'hints.json').read_text())
        for row in history['all']:
            if row['state']=='unmarked' and not online:
                continue
            if online[str(row['tick'])] != json.loads(json.dumps(row)):
                raise ValueError(f"inline estimate differs at {row['tick']}")
        print('Inline estimates match replay')
    truth = json.loads((folder/'truth.json').read_text())
    expected = list(range(mark['step'],max(map(int,truth))+1))
    if [row['tick'] for row in history['all']] != expected:
        raise ValueError('missing observation ticks')
    summary = dict(outage=outage)
    for mode, rows in history.items():
        stats = score(rows,truth,mark['frame'])
        summary[mode] = stats
        print(mode,stats)
        if mode.endswith('dropout'):
            window = [r for r in rows if outage <= r['tick'] < outage+10]
            if window:
                stats['window'] = score(window,truth,mark['frame'])
                print('  during outage',stats['window'])
    (folder/'metrics.json').write_text(json.dumps(summary,indent=2))
