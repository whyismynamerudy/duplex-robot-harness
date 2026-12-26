"""Score RGB-D landmark replays or the inline shovel replay after inference."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import numpy as np
from adapter.lift import LiftEvidence
from adapter.landmark import Landmark


def replay(folder, mark):
    # Bind the actual click only when dispatched, matching the live frame gap.
    landmark = Landmark(lift=True)
    hints = {}
    for path in sorted(folder.glob('*.npz')):
        tick = int(path.stem)
        if tick < mark['frame']:
            continue
        with np.load(path) as arrays:
            images, vision, cameras = {}, {}, {}
            for key in ('head','left_wrist','right_wrist'):
                images[key] = arrays[key]
                vision['cam_'+key] = dict(depth=arrays[key+'_depth'])
                fx,fy,cx,cy = arrays[key+'_K']
                cameras[key] = SimpleNamespace(pose=arrays[key+'_pose'],fx=fx,fy=fy,cx=cx,cy=cy)
            landmark.observe(tick,images,vision,cameras)
        if tick == mark['step']:
            landmark.mark(mark['frame'],mark['xy'])
            if not landmark.track:
                raise ValueError('untracked mark')
        if tick > mark['step']:
            hints[str(tick)] = landmark.track.evidence.latest
    return hints


def score(folder):
    load = lambda name: json.loads((folder / name).read_text())
    mark = next(a for a in load('commands.json') if a['name'] == 'move_xy')
    inline = (folder/'messages.json').exists()
    hints = replay(folder, mark)
    if inline:
        if hints != load('hints.json'):
            raise ValueError('inline and offline advice differ')
        messages = load('messages.json')
        if not messages or any(len(text)>120 for text in messages.values()):
            raise ValueError('invalid policy messages')
        if [(a['action'],a['step']) for a in load('actions.json')] != [
                (a['name'],a['step']) for a in load('commands.json')]:
            raise ValueError('command timing changed')
        if [a['status'] for a in load('actions.json')] != [
                a.get('expected','completed') for a in load('commands.json')]:
            raise ValueError('scripted action outcomes changed')
    evidence = LiftEvidence()
    predictions = {}
    withheld = 0
    for key in sorted(hints,key=int):
        if int(key) <= mark['step']:
            continue
        row = hints[key]
        if inline:
            evidence.latest = row
            if row['verdict'] in ('unknown','uncertain','unconfirmed'):
                withheld += 1
                expected = f"memory: lift {row['verdict']}; verify 100mm before done"
                if messages[key].split(' | ')[0] != expected or ' | xyz ' in messages[key]:
                    raise ValueError(f'unsafe lift disclosure at {key}')
            if evidence.hint() not in messages[key]:
                raise ValueError(f'hint missing from policy input at {key}')
        predictions[key] = row
    truth = load('truth.json')
    origin = truth[str(mark['frame'])][2]
    if list(map(int,predictions)) != list(range(mark['step']+1,max(map(int,truth))+1)):
        raise ValueError('missing ticks')
    supported = high = premature = hits = unknown = 0
    for key, data in predictions.items():
        actual = (truth[key][2]-origin)*1000
        call = data['verdict']=='supported'
        supported += call
        high += actual>=100
        premature += call and actual<100
        hits += call and actual>=100
        unknown += data['verdict']=='unknown'
    finish = next((str(a['frame']) for a in load('commands.json') if a['name']=='done'),None)
    return dict(withheld=withheld if inline else None,
                finish_input=messages[finish] if inline and finish else None,
                finish_estimate=predictions[finish] if inline and finish else None,
                inline=inline, ticks=len(predictions), unknown=unknown,
                actual_high=high, supported=supported, false_high=premature,
                true_high=hits, final_truth_mm=round(actual,2), final=data,
                final_message=messages[key] if inline else None)


if __name__ == '__main__':
    for folder in sys.argv[1:]:
        print(json.dumps(score(Path(folder))))
