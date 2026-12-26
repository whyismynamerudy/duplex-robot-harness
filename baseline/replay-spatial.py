"""Replay head RGB and known image perturbations without model or simulator access."""
import json
from pathlib import Path
import sys
from time import perf_counter

import cv2
import numpy as np
from adapter.spatial import SpatialMemory

root = Path(sys.argv[1])
seeds = json.loads(Path(sys.argv[2]).read_text())
cv2.setNumThreads(1)
times = []
for row in seeds:
    layout, xy = row['layout'], row['xy']
    path, = root.glob(f'episode_{layout:07d}_cam_head_*.mp4')
    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS)
    memory = SpatialMemory()
    count = visible = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        start = perf_counter()
        memory.observe(count, count/fps, rgb)
        # The video has extra render frames. Use the decision tick as an
        # approximate index for replay, never as a claim of exact alignment.
        if count == row['source_tick']:
            first = rgb.copy()
            assert memory.mark(count, xy, count/fps), row
        elif count > row['source_tick']:
            times.append((perf_counter()-start)*1000)
        visible += int(memory.current(count/fps) is not None)
        count += 1
    assert count == int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) and count > row['source_tick'] + 2
    cap.release()

    # Known transformations on a real first frame, independent of episode outcomes.
    probe = SpatialMemory()
    probe.observe(0,0,first)
    assert probe.mark(0,xy,0)
    x,y=xy
    blocked = first.copy()
    blocked[y-32:y+33,x-32:x+33] = 0
    shift = cv2.warpAffine(first, np.float32([[1,0,-31],[0,1,17]]), (640,480))
    for i,image in enumerate([first,first,blocked,blocked,shift,shift],1):
        probe.observe(i,i*.1,image)
        point = probe.current(i*.1)
        if i in (1,3,4,5):
            assert point is None, (layout,i,point)
        else:
            expected=(x,y) if i==2 else (x-31,y+17)
            assert point and point.xy==expected, (layout,i,point,expected)
    print(json.dumps(dict(layout=layout,frames=count,tracked_frames=count-row['source_tick']-1,matched=visible,
          events=[e['kind'] for e in memory.events],controlled_probe='pass')))
print(json.dumps(dict(samples=len(times),median_ms=round(float(np.median(times)),2),
                      p90_ms=round(float(np.percentile(times,90)),2))))
