"""Collect one completed batch by exact SSH log and episode IDs, without a live session."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

cli = argparse.ArgumentParser()
cli.add_argument('log', type=Path, help='Mac console log from live-six')
cli.add_argument('output', type=Path)
cli.add_argument('--videos', action='store_true')
args = cli.parse_args()
base = Path(__file__).resolve().parent
host = os.getenv('DUPLEX_HOST') or (base/'.local/ssh-host').read_text().strip()
if not host or host.startswith('-'):
    cli.error('Set DUPLEX_HOST to an SSH destination')
text = args.log.read_text()
ids = re.findall(r'^Mac session ([0-9a-f]{32})$', text, re.M)
logs = re.findall(r'^Eagle log (logs/duplex-[0-9a-f]{24}\.log)$', text, re.M)
if len(logs) != 1 or len(ids) != 6 or len(set(ids)) != 6:
    cli.error('Expected a single six-episode log')
remote = '~/projects/duplex-robot-harness'
command = (f'cd {remote} && test "$(cat {logs[0]}.exit)" = 0 && '
           f'grep ROBODOJO_RUN_ID= {logs[0]}')
result = subprocess.check_output(['ssh', host, command], text=True)
runs = set(re.findall(r'ROBODOJO_RUN_ID=(baseline_[0-9]+T[0-9]+Z_[0-9]+)', result))
if len(runs) != 1:
    cli.error('No unique RoboDojo run ID')
run = runs.pop()
directory = f'dojo6/eval_result/RoboDojo/general_pickup/RUARepro/arx_x5/0_baseline/{run}'
out = args.output
out.mkdir(parents=True, exist_ok=True)
if any(p.name not in ids for p in out.glob('*/episode.json')):
    cli.error('Output already contains a different run')

def fetch(path, destination):
    subprocess.run(['scp', '-q', f'{host}:{remote}/{path}', str(destination)], check=True)

for session in ids:
    folder = out/session
    folder.mkdir(exist_ok=True)
    shutil.copyfile(base/'.mac/runs'/session/'events.jsonl', folder/'events.jsonl')
    fetch(f'results/live/{session}/episode.json', folder)
fetch(directory+'/_result.json', out)
if args.videos:
    fetch(directory+'/episode_*.mp4', out)
subprocess.run([sys.executable, str(base/'summarize-six.py'), str(out)], check=True)
