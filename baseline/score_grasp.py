"""Check per-layout diagnostics against RoboDojo's separately written scores."""
import argparse
import json
from pathlib import Path


def score(run, official, inject=False, clock=False):
    scores = {r['layout_id']: r['success'] for r in official['details'].values()}
    layouts = [5] if clock else list(range(6))
    if official['eval_time'] != len(layouts) or set(scores) != set(layouts):
        raise ValueError('unexpected layout set')
    rows = []
    for i in layouts:
        episode = json.loads((run/f'{i}.json').read_text())
        if episode['layout'] != i or episode['passed'] != scores[i]:
            raise ValueError(f'layout {i} score mismatch')
        events = episode['events']
        attempts = [e for e in events if 'attempt' in e]
        faults = [e for e in events if 'injected' in e]
        # No fault can be injected if the planner never reaches close.
        skipped = (inject and not faults and not scores[i] and not attempts
                   and episode['reason']=='no reachable grasp')
        if len(faults) != int(inject and not skipped):
            raise ValueError(f'layout {i} missing or unexpected injected miss')
        if faults and not any(e.get('failure')=='close' for e in events):
            raise ValueError(f'layout {i} did not detect missing close')
        if len(attempts)>3 or (inject and scores[i] and len(attempts)<2):
            raise ValueError(f'layout {i} invalid retry count')
        rows.append(dict(layout=i,injected=bool(faults),passed=scores[i],lift_mm=episode['lift_mm'],
                         steps=episode['steps'],attempts=len(attempts),
                         failures=[e['failure'] for e in events if 'failure' in e],
                         reason=episode['reason']))
    return dict(miss_test=inject,injections=sum(r['injected'] for r in rows),passed=sum(scores.values()),total=len(rows),
                recovered=sum(r['passed'] and r['attempts']>1 for r in rows),episodes=rows)


if __name__ == '__main__':
    cli = argparse.ArgumentParser()
    cli.add_argument('run',type=Path)
    cli.add_argument('--miss',action='store_true')
    cli.add_argument('--clock',action='store_true')
    args = cli.parse_args()
    path = Path('dojo6/eval_result/RoboDojo/general_pickup/RUARepro/arx_x5/0_scene_baseline')
    official = json.loads((path/args.run.name/'_result.json').read_text())
    print(json.dumps(score(args.run,official,args.miss,args.clock),indent=2))
