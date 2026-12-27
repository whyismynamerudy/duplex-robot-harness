"""One Mac policy per SSH session. No TCP listener or shared login."""
import argparse, json, os, secrets, socket, subprocess, sys, tempfile, time
from pathlib import Path
from dataclasses import replace
os.chdir(Path(__file__).resolve().parent)
root=Path.cwd()/'.mac'
sys.path.insert(0,str(root/'rua'))
os.environ['RUA_DAEMON']=str(root/'ruad')
from rua import Profile, Policy, Skydive, VisionCallback
from rua.serve import parsed_profile, decode_image

class GraspProfile(Profile):
    pixel_action = 'grasp'


def grasp_profile(base):
    if not getattr(Policy, 'supports_grasp', False):
        raise SystemExit('Run mac-setup.sh for the grasp command patch')
    return GraspProfile(
        cameras=base.cameras, clickable=('head',), direct=True,
        controls=tuple(c for c in base.controls if c.name in ('left','right')),
        action_timeout=45, max_actions=8, max_age=base.max_age,
        max_reconnects=base.max_reconnects,
        help=('Select left or right arm first. Then use grasp on the center of the requested '
              'object in the head camera. One grasp automatically approaches, closes, lifts '
              'and retries empty grasps. Wait for its receipt while moving. Only cancel '
              'to interrupt. If it fails, reassess the scene and choose a new point. '
              'The wrist cameras are read-only.'))


class Diagnostic(Skydive):
    def ask(self, ticket, text, im):
        result = super().ask(ticket, text, im)
        if ticket >= 0 and ' State: memory: lift ' in text:
            hint = text.rsplit(' State: memory: ', 1)[1].split(' | ', 1)[0]
            self.log('lift_sent', ticket=ticket, hint=hint)
        return result

    def receive(self,event,at):
        if event['type']=='error':
            err=event.get('error',{})
            print('Service error',err.get('code'),err.get('param'),str(err.get('message'))[:250],flush=True)
        return super().receive(event,at)

def handle(p,r):
    op=r['op']
    if op=='reset':
        if p.thread: raise ValueError('Only one session allowed')
        p.reset(r['goal'])
        print('Mac session',p.run_id,flush=True)
        return p.run_id
    if op=='observe':
        stamp=time.monotonic()-r['age']
        return p.submit(r['seq'],{k:decode_image(v) for k,v in r['images'].items()},r['status'],captured=stamp)
    if op=='poll':
        a=p.poll()
        return a.wire(time.monotonic()) if a else None
    if op=='valid': return p.valid(r['key'])
    if op=='predict': return p.predict_next(r['key'],r['expected'])
    if op=='feedback': return p.feedback(r['key'],r['status'],r['detail'],endpoint_ok=r['ok'])
    raise ValueError(op)

def check_memory_session(journal):
    entries = [json.loads(line) for line in journal.splitlines()]
    events = [entry['event'] for entry in entries]
    print('Memory session finished', events.count('dispatch'), 'dispatches',
          events.count('timeout'), 'timeouts', flush=True)
    if 'dispatch' not in events:
        raise RuntimeError('No actions dispatched, stopping before next session')
    for entry in entries:
        if entry['event'] == 'limit' and entry.get('why') in ('connection', 'stale clicks', 'idle'):
            raise RuntimeError(f"Stopping before next session after {entry['why']} limit")


GRASP_TARGETS = ('mint green scissors', 'lavender plastic shovel', 'conch shell',
                 'white toy car', 'blue race toy car', 'mint green alarm clock')


def check_grasp_goal(mode, index, goal):
    expected = GRASP_TARGETS[index if mode == 'live-grasp-six' else 3]
    if expected not in goal.lower():
        raise RuntimeError(f'Expected {expected} before connecting')


def run(mode):
    if sys.platform!='darwin': raise SystemExit('Requires native macOS')
    host=os.getenv('DUPLEX_HOST')
    if not host and Path('.local/ssh-host').is_file():
        host=Path('.local/ssh-host').read_text().strip()
    if not host or host.startswith('-'):
        raise SystemExit('Set DUPLEX_HOST to your SSH destination')
    profile=parsed_profile(json.loads((root/'rua/examples/direct.json').read_text()))
    grasp = mode in ('offline-grasp','live-grasp','live-grasp-six')
    if grasp:
        profile = grasp_profile(profile)
    lift = os.getenv('DUPLEX_LIFT') == '1'
    if lift and mode not in ('memory-one', 'memory-six'):
        raise SystemExit('Lift advice requires memory-one or memory-six')
    memory = grasp or mode in ('memory-one', 'memory-six')
    recovery = mode == 'offline-recovery' or memory
    if recovery and not getattr(Policy, 'supports_reply_drain', False):
        raise SystemExit('Run mac-setup.sh to install the RUA recovery patch')
    count=6 if mode in ('live-six','memory-six','live-grasp-six') else 1
    if not grasp and mode not in ('live-pickup','live-six','memory-six','memory-one','offline-timing','offline-spatial','offline-recovery'):
        profile=replace(profile,max_reconnects=0)
    start = int(os.getenv('DUPLEX_START_LAYOUT', '0'))
    if start and (mode != 'memory-six' or not lift or start not in range(1,6)):
        raise SystemExit('Start layout requires a lift batch and index 1..5')
    if lift and not getattr(Policy,'supports_forecast_drain',False):
        raise SystemExit('Run mac-setup.sh for forecast recovery')
    print('Reconnect limit',profile.max_reconnects,'max frame age',profile.max_age,flush=True)
    commands=iter([{'action':'left'},{'action':'move_z','mm':10},{'action':'done'}])
    live=mode in ('live-grasp-six','live-grasp','live-check','live-pickup','live-six','memory-six','memory-one')
    remote='/tmp/duplex-'+secrets.token_hex(12)
    cmd='python -u adapter/mac_link.py'
    if grasp:
        cmd='bash batch-eagle.sh '+mode
    if mode=='sim-check':
        cmd='DUPLEX_MOTION_CHECK=1 CHECK_LAYOUTS=1 bash baseline.sh --scene-check >logs/mac-scene.log 2>&1 && grep -q "SCENE_CHECK_PASS 0 " logs/mac-scene.log && grep -E "OFFLINE_MOTION|SCENE_CHECK_PASS" logs/mac-scene.log'
    if mode in ('offline-timing','offline-spatial','offline-recovery'):
        from offline_timing import TimingBackend
        cmd='bash offline-timing.sh' + (' spatial' if mode=='offline-spatial' else '')
    if mode=='live-pickup':
        cmd='DUPLEX_LIVE=1 LIVE_LAYOUTS=1 bash baseline.sh >logs/mac-pickup.log 2>&1'
    if mode=='live-six':
        cmd='bash batch-eagle.sh'
    if mode=='memory-six':
        cmd=f'bash batch-eagle.sh memory-lift {start}' if lift else 'bash batch-eagle.sh memory'
    if mode=='memory-one':
        cmd='bash batch-eagle.sh shovel-lift' if lift else 'bash batch-eagle.sh shovel'
    with tempfile.TemporaryDirectory(dir=root) as folder, socket.socket(socket.AF_UNIX) as listener:
        local=folder+'/s'
        listener.bind(local)
        listener.listen(1)
        listener.settimeout(1)
        ssh=subprocess.Popen(['ssh','-T','-o','ExitOnForwardFailure=yes','-R',remote+':'+local,
            host,f'cd ~/projects/duplex-robot-harness && source activate.sh && export DUPLEX_SOCKET={remote} && trap "rm -f {remote}" EXIT && {cmd}'])
        try:
            for index in range(start,count):
                print('Episode',index+1,'of',count,flush=True)
                if mode=='offline-grasp':
                    from offline_timing import TimingBackend
                    backend=TimingBackend()
                    mark=json.loads(Path('fixtures/grasp-marks.json').read_text())['3']
                    x,y=mark['pixel']
                    backend.script=[(350,dict(action=mark['arm'])),(450,dict(action='grasp',x=x,y=y)),
                                    (350,dict(action='done'))]
                elif mode in ('offline-timing','offline-spatial','offline-recovery'):
                    backend=TimingBackend(spatial=mode=='offline-spatial', recovery=mode=='offline-recovery')
                else:
                    backend=Diagnostic(use_codex_login=True) if live else VisionCallback(lambda *_:next(commands))
                if recovery:
                    backend.reply_drain_seconds = 1.0
                deadline=time.monotonic()+420
                while ssh.poll() is None and time.monotonic()<deadline:
                    try: conn,_=listener.accept(); break
                    except socket.timeout: continue
                else: raise SystemExit('No Eagle connection')
                with conn, conn.makefile('rb') as reader, Policy(profile,backend,output=root/'runs',lookahead=backend.streaming) as p:
                    conn.settimeout(45)
                    while line:=reader.readline(8000000):
                        request=json.loads(line)
                        if grasp and request['op']=='reset':
                            check_grasp_goal(mode,index,request['goal'])
                        if mode=='memory-one' and request['op']=='reset' and 'shovel' not in request['goal'].lower():
                            raise RuntimeError('Expected shovel layout before connecting')
                        if memory and request['op']=='observe':
                            state=request['status']
                            if not state.startswith('memory:') or len(state)>120:
                                raise RuntimeError('invalid memory payload')
                            if request['seq'] % 30 == 0:
                                print('Memory',request['seq'],state,flush=True)
                        result=handle(p,request)
                        conn.sendall(json.dumps(dict(value=result,stop=p.stop_event.is_set())).encode()+b'\n')
                if memory:
                    journal=(root/'runs'/p.run_id/'events.jsonl').read_text()
                    check_memory_session(journal)
            if mode=='offline-recovery':
                from offline_timing import verify_recovery
                verify_recovery(root/'runs'/p.run_id/'events.jsonl')
            if mode=='offline-spatial':
                journal=(root/'runs'/p.run_id/'events.jsonl').read_text()
                entries=map(json.loads,journal.splitlines())
                hints=[entry['status'] for entry in entries if entry['event']=='spatial_input']
                if not any('px ' in hint or 'lost ' in hint for hint in hints):
                    raise RuntimeError('No spatial evidence reached the policy')
                print('Spatial prompts',len(hints),flush=True)
            status=ssh.wait(timeout=80)
            if mode=='live-pickup' and status==0:
                subprocess.run(['ssh',host,f'cat ~/projects/duplex-robot-harness/results/live/{p.run_id}/episode.json'],check=True)
            return status
        finally:
            if ssh.poll() is None:
                ssh.terminate()
                ssh.wait()
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('mode',choices=['offline-grasp','live-grasp','live-grasp-six','offline-check','live-check','sim-check','live-pickup','live-six','memory-six','memory-one','offline-timing','offline-spatial','offline-recovery'])
    sys.exit(run(cli.parse_args().mode))
