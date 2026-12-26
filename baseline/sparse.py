import json,pathlib,sys,urllib.request,urllib.parse,shutil,concurrent.futures,time
P=pathlib.Path
root=P('dojo')
prefixes={'Assets/Robots/x5/','Assets/Sensor/','Assets/ASSET_VERSION.json','Assets/Object/RoboDojo/Clutter/clutter.yml','Assets/Object/RoboDojo/Rigid/uuid_map.json'}
for i in range(6):
 d=json.loads(P(f'layouts/{i}.json').read_text())
 prefixes.add(f'Assets/Eval_Layout/RoboDojo/arx_x5/0/general_pickup_{i}.json')
 for typ in ['Rigid','Geometry']:
  for key,group in d[typ].items():
   for obj in group:
    prefixes.add(f"Assets/Object/RoboDojo/{'Clutter' if obj.get('type')=='cluttered' else typ}/{key}/{obj['category_idx']:05d}/")
 prefixes.update(['Assets/Room/'+d['Room']['default']+'/', 'Assets/Material/'+d['Table']['default']+'/', 'Assets/Material/'+d['Ground']['materials']['default']+'/', 'Assets/Background/'+d['Background']['category_name']])
files={p:int(n) for n,p in (s.split('\t') for s in P('results/asset-index.tsv').read_text().splitlines()) if p.startswith(tuple(prefixes)) and '/Annotation/' not in p and '/.thumbs/' not in p}
print(len(files),sum(files.values()),'bytes',flush=True)
for prefix in sorted(prefixes):
 if not any(p.startswith(prefix) for p in files):raise ValueError(prefix)
def fetch(p):
 assert '..' not in P(p).parts and p.startswith('Assets/')
 dest=root/p
 if dest.exists() and dest.stat().st_size==files[p]:return
 dest.parent.mkdir(exist_ok=True,parents=True)
 tmp=dest.with_suffix(dest.suffix+'.part')
 url='https://huggingface.co/datasets/RoboDojo-Benchmark/RoboDojo/resolve/7289160159f99f9a65d3dc56921b053e14676326/'+urllib.parse.quote(p)
 for i in range(3):
  try:
   with urllib.request.urlopen(url,timeout=60) as r,tmp.open('wb') as out:shutil.copyfileobj(r,out)
   assert tmp.stat().st_size==files[p],p
   tmp.replace(dest)
   return
  except Exception:
   if i==2:raise
   time.sleep(2**i)
if '--fetch' in sys.argv:
 assert shutil.disk_usage('.').free - sum(n for p,n in files.items() if not (root/p).is_file())>7*1024**3
 with concurrent.futures.ThreadPoolExecutor(4) as pool:list(pool.map(fetch,files))
 print('Verified all file sizes')
