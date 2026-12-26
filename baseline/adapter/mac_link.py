"""Synchronous single-episode policy over a private forwarded Unix socket."""
import base64, json, os, socket, threading, time
from types import SimpleNamespace
from PIL import Image
from rua.providers import jpeg

class MacPolicy:
    def __init__(self):
        self.stop_event = threading.Event()
        self.pending_start = None

    def __enter__(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(8)
        self.sock.connect(os.environ['DUPLEX_SOCKET'])
        self.reader = self.sock.makefile('rb')
        return self

    def __exit__(self, *args):
        self.reader.close()
        self.sock.close()

    def rpc(self, op, **fields):
        self.sock.sendall(json.dumps(dict(op=op, **fields), allow_nan=False).encode()+b'\n')
        line = self.reader.readline(65536)
        if not line:
            raise ConnectionError('Mac policy disconnected')
        reply = json.loads(line)
        if reply['stop']:
            self.stop_event.set()
        return reply['value']

    def reset(self, goal):
        self.run_id = self.rpc('reset', goal=goal)

    def submit(self, seq, images, status, *, captured):
        data = {k:base64.b64encode(jpeg(Image.fromarray(v))).decode() for k,v in images.items()}
        return self.rpc('observe', seq=seq, images=data, status=status, age=time.monotonic()-captured)

    def poll(self):
        start = time.monotonic()
        a = self.rpc('poll')
        if a:
            self.action = SimpleNamespace(**a)
            self.start_deadline = start + a['valid_for_ms']/1000
            self.pending_start = a['id']
            return self.action

    def valid(self, key):
        # Check the live lease every tick. The source frame only gates starting
        # motion. Once moving, RUA checks ongoing observations and its timeout.
        if self.stop_event.is_set() or not self.rpc('valid', key=key) or self.stop_event.is_set():
            return False
        if self.pending_start == key:
            if time.monotonic() >= self.start_deadline:
                return False
            self.pending_start = None
        return True

    def predict_next(self, key, expected):
        return self.rpc('predict', key=key, expected=expected)

    def feedback(self, key, status, detail, *, endpoint_ok):
        return self.rpc('feedback', key=key, status=status, detail=detail, ok=endpoint_ok)

if __name__=='__main__':
    import numpy as np
    from pathlib import Path
    source=Path('results/scene-check/0')
    images={k:np.asarray(Image.open(source/(v+'.png')).convert('RGB')) for k,v in
            [('head','head'),('left','left_wrist'),('right','right_wrist')]}
    with MacPolicy() as policy:
        policy.reset('Simulated tabletop connectivity check. Select the left arm as your first action. Do not move the robot.')
        for seq in range(450):
            policy.submit(seq,images,'Simulated still frame. No arm selected.',captured=time.monotonic())
            action=policy.poll()
            if action:
                print('Eagle received',action.name,'from frame',action.frame,'(execution disabled)',flush=True)
                if action.name!='left' or not policy.valid(action.id):
                    raise SystemExit('Unexpected or stale selection')
                policy.feedback(action.id,'completed','left arm selected, no motion',endpoint_ok=True)
                break
            if policy.stop_event.wait(.1):
                raise SystemExit('Policy stopped before a command arrived')
        else:
            raise SystemExit('No action received')
