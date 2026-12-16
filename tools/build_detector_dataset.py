import importlib.util,json,os,sys,numpy as np,cv2
spec=importlib.util.spec_from_file_location("ds","dartscorer.py"); ds=importlib.util.module_from_spec(spec); spec.loader.exec_module(ds)
H=np.array(json.load(open('/mnt/user-data/uploads/calibration.json'))['H'])
D='/mnt/user-data/uploads/Dartcounter/debug/'
rs=lambda i: cv2.resize(i,(1280,720)) if i.shape[1]!=1280 else i
files=sorted(f for f in os.listdir(D) if f.endswith('.jpg') and f[:6]>='200000')
X0,Y0,X1,Y1=330,60,960,560
det=None; n={'train':0,'val':0}; prev=None
def t(f): return int(f[:2])*3600+int(f[2:4])*60+int(f[4:6])
for f in files:
    tag=f.split('_')[2].split('.')[0]; im=rs(cv2.imread(D+f))
    if prev is not None and t(f)-prev>600: det=None
    prev=t(f)
    if tag=='empty':
        det=ds.DartDetector(H,im.shape); det.set_empty(im); continue
    if det is None: continue
    res=det.find(det.look(im))
    split='val' if f[:6]>='220000' else 'train'
    crop=im[Y0:Y1,X0:X1]; w,h=X1-X0,Y1-Y0
    name=f[:-4]
    cv2.imwrite(f'/tmp/yo/{split}/images/{name}.jpg',crop)
    lines=[]
    for d in res:
        ys,xs=np.where(d['mask']); x0,x1=xs.min()+det.x0-X0-6,xs.max()+det.x0-X0+6; y0,y1=ys.min()+det.y0-Y0-6,ys.max()+det.y0-Y0+6
        x0,y0=max(0,x0),max(0,y0); x1,y1=min(w,x1),min(h,y1)
        lines.append(f"0 {(x0+x1)/2/w:.5f} {(y0+y1)/2/h:.5f} {(x1-x0)/w:.5f} {(y1-y0)/h:.5f}")
    open(f'/tmp/yo/{split}/labels/{name}.txt','w').write('\n'.join(lines))
    n[split]+=1
print(n)
