import json,urllib.request,re
url='https://huggingface.co/api/datasets/RoboDojo-Benchmark/RoboDojo/tree/7289160159f99f9a65d3dc56921b053e14676326/Assets?recursive=true&limit=1000'
size=n=0;out=open("results/asset-index.tsv","w")
while url:
 with urllib.request.urlopen(url,timeout=20) as r:
  entries=json.load(r)
  for f in entries:
   if f["type"]=="file":print(f["size"],f["path"],sep="\t",file=out);size+=f['size'];n+=1
  print(n,size,flush=True)
  m=re.search('<([^>]+)>; rel="next"',r.headers.get('Link',''))
  url=m[1] if m else None
