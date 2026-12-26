"""Create isolated pose variants for offline, open-loop motion replay."""
import json
import math
from pathlib import Path
import sys

# Source layout, dx and dy in mm, world yaw in degrees. Keep the original
# clicks and arm trajectory, including any misses due to the changed pose.
VARIANTS = [(0, -4, 3, 6), (1, 7, -6, -12), (2, 4, -4, 15), (5, -9, 7, -18)]


def generate(directory):
    directory.mkdir()
    for index, (source, dx, dy, yaw) in enumerate(VARIANTS):
        scene = json.loads(Path(f'layouts/{source}.json').read_text())
        target, = [obj for group in scene['Rigid'].values() for obj in group
                   if obj.get('label') == 'target']
        target['default_pos'][0] += dx/1000
        target['default_pos'][1] += dy/1000
        a = math.radians(yaw)/2
        c,s = math.cos(a),math.sin(a)
        w,x,y,z = target['default_ori']
        target['default_ori'] = [c*w-s*z,c*x-s*y,c*y+s*x,c*z+s*w]
        (directory/f'general_pickup_{index}.json').write_text(json.dumps(scene))
    (directory/'variants.json').write_text(json.dumps(VARIANTS))


if __name__ == '__main__':
    generate(Path(sys.argv[1]))
