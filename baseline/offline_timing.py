"""Offline streaming stand-in. No credentials, network client or model."""
import json
import threading
import time

from rua import Backend, Command


class TimingBackend(Backend):
    streaming = True

    def __init__(self, spatial=False, recovery=False):
        self.script = RECOVERY if recovery else None
        self.spatial = spatial
        super().__init__()
        self.delays = [467, 688, 878, 965] * 4 + [1200, 1400, 1900]
        self.attempt = 0
        self.frames = []

    def connect(self, task, epoch, log):
        self.close()
        super().connect(task, epoch, log)
        self.last_encoded = -1
        self.sent_at = 0
        self.phase = None
        self.ticket = None

    def close(self):
        self.dead.set()

    def later(self, delay, callback):
        dead = self.dead
        def deliver():
            if not dead.is_set():
                callback()
        timer = threading.Timer(delay / 1000, deliver)
        timer.daemon = True
        timer.start()

    def present(self, frame, im, phase):
        self.phase = phase
        if phase != "READY":
            self.ticket = None
        def send():
            self.last_encoded = frame
            self.sent_at = time.monotonic()
            self.frames.append(self.sent_at)
            self.log('bridge_frame', epoch=self.epoch, frame=frame)
        self.later(100, send)

    def ask(self, ticket, text, im):
        if ticket < 0:
            return
        if self.spatial:
            self.log('spatial_input',ticket=ticket,status=text.rsplit(' State: ',1)[-1].split('. Source pixels')[0])
        idx = self.attempt
        self.attempt += 1
        delay = self.delays[idx] if idx < len(self.delays) else 467
        if idx == 0:
            payload = dict(action='right' if self.spatial else 'left')
        elif self.spatial and idx == 1:
            # Replay the first layout's recorded click as a fixture only.
            payload = dict(action='move_xy', x=492, y=213)
        elif idx < len(self.delays):
            payload = dict(action='move_z', mm=10 if idx % 2 else -10)
        else:
            payload = dict(action='done')
        if self.script is not None:
            delay, payload = self.script[idx]
        self.ticket = ticket
        self.log('injected', ticket=ticket, ms=delay, command=payload)
        if delay is None:  # simulate a completely silent peer
            return
        def reply():
            now = time.monotonic()
            if self.phase != 'READY' or now - self.sent_at > 1:
                self.log('ignored_command', ticket=ticket, phase=self.phase, frame_age=now-self.sent_at)
                return
            # Like Skydive, the wire has no ticket. Attribute to the current
            # invitation at delivery so unsafe overlapping asks fail the test.
            if self.ticket is not None:
                self.log('delivery', original=ticket, assigned=self.ticket)
                self.post(Command(self.epoch, now, json.dumps(payload), self.ticket))
                self.ticket = None
        self.later(delay, reply)


RECOVERY = [(300, dict(action='left'))]
for step in (10, -10, 10, -10):
    RECOVERY.extend([(1900, dict(action='move_z', mm=40)),
                     (350, dict(action='move_z', mm=step))])
RECOVERY += [(None, dict(action='move_z', mm=40))]
RECOVERY += [(250, dict(action='cancel'))] * 8
RECOVERY += [(350, dict(action='done'))]


def verify_recovery(path):
    events = [json.loads(line) for line in path.read_text().splitlines()]
    def rows(kind):
        return [e for e in events if e['event'] == kind]
    late = [e['ticket'] for e in rows('injected') if e['ms'] == 1900]
    decisions = rows('decision')
    checks = {
        'late replies discarded': len(late) == 4 and late == [
            e['ticket'] for e in rows('discard') if e.get('reason') == 'old observation'],
        'no reassignment': len(rows('delivery')) == len(RECOVERY)-1 and all(
            e['original'] == e['assigned'] for e in rows('delivery')),
        'fresh decisions only': [e['name'] for e in decisions] == ['left'] + ['move_z']*4 + ['done']
            and [e['mm'] for e in decisions if e['name']=='move_z'] == [10,-10,10,-10]
            and all(e['age_ms'] < 1800 for e in decisions),
        'all decisions dispatched': [e['id'] for e in decisions] == [e['id'] for e in rows('dispatch')],
        'all receipts completed': [e['id'] for e in decisions] == [
            e['id'] for e in rows('receipt') if e['result'] == 'completed'],
        'bounded resets': [e['reason'] for e in rows('reconnect')] ==
            ['expired streaming request', 'repeated idle cancels'] and not rows('limit'),
        'idle cancellation': len(rows('model_cancel')) == 8,
    }
    for check, passed in checks.items():
        if not passed:
            raise RuntimeError(f'Recovery check failed: {check}, see {path}')
    print('Recovery checks passed:', ', '.join(checks))
