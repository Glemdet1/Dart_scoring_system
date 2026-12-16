"""Replays saved debug pictures turn by turn and compares the result with the corrected score.

Usage (from the project root):  DBG=path/to/debug/ CALIB=path/to/calibration.json python tests/eval_turns.py [helper]
The "truth" of a turn is what was typed in with the manual correction (EDIT lines in debug/log.txt).
Optional env: THR, MINPT (detector thresholds for experiments).
"""
import json, sys, re, os, ast
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np, cv2
import dartcounter as ds
use_helper=len(sys.argv)>1 and sys.argv[1]=="helper"
H=np.array(json.load(open(os.environ.get('CALIB','calibration.json')))['H'])
D=os.environ.get('DBG','debug/')
if not D.endswith(os.sep): D+=os.sep
lines=open(D+'log.txt',encoding='utf-8').read().split('\n')
starts=[i for i,l in enumerate(lines) if l.startswith('=== started')]
turns=[]
for a,b in zip(starts,starts[1:]+[len(lines)]):
    cur={'files':[],'counted':[],'truth':None,'ref':None}; lastempty=None; pend=None
    for l in lines[a:b]:
        m=re.search(r"EDIT \((\w+)\): counted (\[.*?\]) -> (\[.*?\]) \|",l)
        if m: cur['truth']=ast.literal_eval(m.group(3)); continue
        m=re.search(r"saved (\S+)",l)
        if m:
            f=m.group(1)
            if f.endswith('_empty.jpg'):
                if cur['files'] and cur['ref']:
                    cur['truth']=cur['truth'] if cur['truth'] is not None else cur['counted']
                    turns.append(cur)
                lastempty=f; cur={'files':[],'counted':[],'truth':None,'ref':f}
            else:
                if cur['ref'] is None: cur['ref']=lastempty
                cur['files'].append(f)
            continue
        m=re.search(r"dart (\d): (\S+) = ",l)
        if m: cur['counted'].append(m.group(2))
rs=lambda i: cv2.resize(i,(1280,720)) if i.shape[1]!=1280 else i
game=ds.Game("501",True,["A"]); game.started=True
ok=0;n=0;bad=[]
tot_d=0; wrong_d=0
for T in turns:
    fs=[f for f in T['files'] if os.path.exists(D+f)]
    if not fs or not T['ref'] or not os.path.exists(D+T['ref']): continue
    lg=[]
    game.reset(); game.started=True
    sc=ds.Scorer(H,(720,1280,3),game,log=lambda m: lg.append(m))
    if use_helper: sc.helper=ds.load_helper(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),'helpers','extra_detector_onnx.py'))
    if os.environ.get('THR'): sc.det.thr=float(os.environ['THR'])
    if os.environ.get('MINPT'): sc.det.min_point=float(os.environ['MINPT'])
    sc.set_empty(rs(cv2.imread(D+T['ref'])),0.0)
    t=1.0
    for f in fs:
        im=rs(cv2.imread(D+f)); t+=0.5
        for j in range(8): sc.process(im,t+j*0.3)
        t+=3
    got=sorted(l for l,_ in game.turn if l!='Miss')
    want=sorted(x for x in T['truth'] if x!='Miss')
    n+=1; ok+=got==want
    # per-dart mismatch count (multiset difference)
    from collections import Counter
    d=sum((Counter(want)-Counter(got)).values()); tot_d+=len(want); wrong_d+=d
    if got!=want: bad.append((fs[0],got,want))
print('turns correct',ok,'/',n,' darts correct',tot_d-wrong_d,'/',tot_d)
for b in bad: print(' BAD',b)
