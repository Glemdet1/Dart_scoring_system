"""Checks that pairs of empty-board pictures (debug/*_empty.jpg) never produce a phantom dart.

Usage (from the project root):  DBG=path/to/debug/ CALIB=path/to/calibration.json python tests/empty_check.py
"""
import sys,json,os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np,cv2
import dartcounter as ds
H=np.array(json.load(open(os.environ.get('CALIB','calibration.json')))['H']); D=os.environ.get('DBG','debug/')
if not D.endswith(os.sep): D+=os.sep
fs=sorted([f for f in os.listdir(D) if f.endswith('_empty.jpg')],key=lambda f:os.path.getmtime(D+f))
rs=lambda i: cv2.resize(i,(1280,720)) if i.shape[1]!=1280 else i
det=ds.DartDetector(H,(720,1280,3)); bad=0
for a,b in zip(fs,fs[1:]):
    if os.path.getmtime(D+b)-os.path.getmtime(D+a)>1800: continue
    det.set_empty(rs(cv2.imread(D+a))); n=len(det.find(det.look(rs(cv2.imread(D+b)))))
    bad+=n>0
print('empty pairs with phantom darts:',bad,'of',len(fs)-1)
