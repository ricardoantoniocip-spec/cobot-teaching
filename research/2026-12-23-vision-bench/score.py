import json,glob,numpy as np
for f in sorted(glob.glob('/tmp/coco/res_*.json')):
    r=json.load(open(f)); k=f.split('res_')[1][:-5]
    pos=[x for x in r if x['pos']]; neg=[x for x in r if not x['pos']]
    ns=sorted([x['score'] for x in neg],reverse=True)
    thr=ns[int(0.1*len(ns))] if ns else 0  # 10% false alarms
    rec=np.mean([x['hit'] and x['score']>thr for x in pos])
    # per class
    pc={n:np.mean([x['hit'] and x['score']>thr for x in pos if x['name']==n]) for n in sorted({x['name'] for x in pos})}
    print(f"{k:12s} anyhit {np.mean([x['hit'] for x in pos]):.2f} recall@10%FA {rec:.2f} thr {thr:.2f} median_s {np.median([x['t'] for x in r]):.2f}", {a:round(b,2) for a,b in pc.items()})
