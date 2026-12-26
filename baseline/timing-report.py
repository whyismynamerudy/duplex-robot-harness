"""Read RUA event logs locally. Report unique observation cadence, not panel refresh rate."""
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

def summarize(path):
    events = [json.loads(line) for line in path.read_text().splitlines()]
    first = {}
    delays = {}
    for e in events:
        if e['event']=='panel':
            first.setdefault(e['tick'],e['t'])
        elif e['event']=='injected':
            delays[e['ticket']]=e['ms']
    times = list(first.values())
    intervals = [(b-a)*1000 for a,b in zip(times,times[1:])]
    print(path.parent.name, 'unique observation intervals',len(intervals),
          'p50/p90 ms',round(statistics.median(intervals)),
          round(statistics.quantiles(intervals,n=10,method='inclusive')[8]))
    if delays:
        results = Counter()
        dispatched = {e['id']:delays[e['ticket']] for e in events if e['event']=='decision'}
        for e in events:
            if e['event'] in ('timeout','decision','discard','ignored_command'):
                delay=delays.get(e.get('ticket'))
                results[delay,e['event'],e.get('reason','')]+=1
        for key,count in results.items():
            print(*key,count)
        receipts = Counter((dispatched[e['id']],e['result']) for e in events if e['event']=='receipt')
        for (ms,status),count in sorted(receipts.items()):
            print(ms,'receipt',status,count)
        print('Shutdown',events[-1]['event']=='shutdown')

for name in sys.argv[1:]:
    summarize(Path(name))
