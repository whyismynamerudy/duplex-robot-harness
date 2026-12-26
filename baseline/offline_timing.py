"""Offline streaming stand-in. No credentials, network client or model."""
import json
import threading
import time

from rua import Backend, Command


class TimingBackend(Backend):
    streaming = True

    def __init__(self, spatial=False):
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
        self.log('injected', ticket=ticket, ms=delay, command=payload)
        def reply():
            now = time.monotonic()
            if self.phase != 'READY' or now - self.sent_at > 1:
                self.log('ignored_command', ticket=ticket, phase=self.phase, frame_age=now-self.sent_at)
                return
            self.post(Command(self.epoch, now, json.dumps(payload), ticket))
        self.later(delay, reply)
