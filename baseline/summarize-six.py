"""Verify one complete six-layout run and summarize only its own episodes."""
import csv
import json
import statistics
import sys
from pathlib import Path
from collections import Counter

root = Path(sys.argv[1])
official = json.loads((root / '_result.json').read_text())
scores = {v['layout_id']: v for v in official['details'].values()}
assert set(scores) == set(range(6)) and official['eval_time'] == 6
rows, decisions, latency = [], [], []
for path in root.glob('*/episode.json'):
    ep = json.loads(path.read_text())
    # Publish only timing and scoring fields. Raw journals stay with the operator.
    journal = path.with_name('events.jsonl')
    metrics = path.with_name('metrics.json')
    if journal.exists():
        events = []
        for line in journal.read_text().splitlines():
            event = json.loads(line)
            if event['event'] not in ('reset','connected','decision','timeout','limit','shutdown','model_cancel'):
                continue
            events.append({k:event[k] for k in ('event','t','goal','id','actions','delay_ms','why') if k in event})
            if event['event']=='reset':
                events[-1]['profile'] = {k:event['profile'][k] for k in ('max_age','max_reconnects')}
        metrics.write_text(json.dumps(events,indent=2)+'\n')
    else:
        events = json.loads(metrics.read_text())
    i = ep['layout']
    assert ep['seed'] == 0 and ep['passed'] == scores[i]['success']
    assert events[0]['event']=='reset' and events[-1]['event']=='shutdown'
    assert events[0]['profile']['max_reconnects']==2
    assert events[0]['profile']['max_age']==1.8
    assert all(x['id'].startswith(path.parent.name) for x in events if x['event']=='decision')
    counts = Counter(x['event'] for x in events)
    statuses = Counter(a.get('status') for a in ep['actions'])
    decisions.extend(x['delay_ms'] for x in events if x['event']=='decision')
    latency.extend(a['frame_to_execution_ms'] for a in ep['actions'] if 'frame_to_execution_ms' in a)
    rows.append(dict(layout=i, target=events[0]['goal'].removeprefix('Pick up the ').removesuffix(' by 10 cm.'),
        passed=ep['passed'], lift_mm=ep['final_lift_mm'], wall_s=ep['wall_s'], steps=ep['steps'],
        holds=ep['holds'], policy_actions=events[-1]['actions'], actions=len(ep['actions']), completed=statuses['completed'],
        cancelled=statuses['cancelled'], failed=statuses['failed'], unfinished=statuses[None],
        reconnects=counts['connected']-1, timeouts=counts['timeout'], end=ep['end'], limit=next((x['why'] for x in events if x['event']=='limit'),''), run_id=path.parent.name))
    if 'memory' in ep:
        memory = ep['memory']
        rows[-1].update(marked=bool(memory['mark']), visible=memory['visible'],
                        observed=memory['observed'], model_cancels=counts['model_cancel'])
rows.sort(key=lambda r:r['layout'])
assert [r['layout'] for r in rows]==list(range(6))
assert abs(sum(r['passed'] for r in rows)/6-official['success_rate'])<0.001
with (root/'episodes.csv').open('w') as f:
    writer=csv.DictWriter(f,fieldnames=rows[0],lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)
def distribution(xs):
    return dict(n=len(xs),p50=statistics.median(xs),p90=statistics.quantiles(xs,n=10,method='inclusive')[8])
summary = dict(passed=sum(r['passed'] for r in rows), total=len(rows),
    median_lift_mm=statistics.median(r['lift_mm'] for r in rows),
    median_wall_s=statistics.median(r['wall_s'] for r in rows),
    totals={k:sum(r[k] for r in rows) for k in ('wall_s','steps','holds','policy_actions','actions','completed','failed','cancelled','unfinished','reconnects','timeouts')},
    decision_ms=distribution(decisions),frame_to_execution_ms=distribution(latency))
if 'marked' in rows[0]:
    summary['memory'] = {key:sum(r[key] for r in rows)
                         for key in ('marked','visible','observed','model_cancels')}
(root/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
