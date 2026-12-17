"""Generate a CST Studio 2026 job from an exported, millimetre-scale ground domain."""
import argparse, json, hashlib
from pathlib import Path
from model import Model
def build(src,job, *, width=.18,step=.006,plating=.020,h=.0994,er=4.1,tol=.005,maxpass=8,margin=1.5,order='Second',freq=(50,100,200,500,1000,2000),z0=5):
    if z0 <= 0:
        raise ValueError('Reference impedance must be positive')
    data=src.read_bytes()
    geo=json.loads(data)
    m=Model(geo['extents'],h=h,er=er,margin=margin)
    for i,pts in enumerate(geo['openings']):
        assert len(pts)==1
        m.polygon('Gap'+str(i),pts[0],-.025,.01)
        m.cut('Reference','Gap'+str(i))
    for k,ps in enumerate(geo['metal']):
        m.polygon('Gnd'+str(k),ps[0])
        for j,pts in enumerate(ps[1:]):
            tool='Slot'+str(k)+'_'+str(j)
            m.polygon(tool,pts,h-.01,h+m.pad+.01)
            m.cut('Gnd'+str(k),tool)
    for i,(k,x,y,d) in enumerate(geo['vias']):
        m.via(i,x,y,'Gnd'+str(k),r=d*.5,plating=plating)
    for i,(name,(x,y)) in enumerate(geo['ports'].items(),start=1):
        vertical=name in {'U1.4','U1.44','U4.65DAC','U4.65FMC'} or (name.startswith(('U9.','U10.','U11.','U12.')) and name.endswith('.4'))
        m.face(i,x,y,vertical,width,step,z0)
    m.setup(freq=freq,order=order,adapt=True,tol=tol,maxpass=maxpass)
    if job.exists(): raise FileExistsError(job)
    m.store(job,ports=geo['ports'],Z0=z0,geometry_sha256=hashlib.sha256(data).hexdigest(),frequencies_MHz=list(freq),target_deltaS=tol,contact_width_mm=width,lip_mm=step,plating_mm=plating)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('geometry',nargs='+',type=Path)
    ap.add_argument('--dest',type=Path,default=Path('local/ground'))
    ap.add_argument('--suffix',default='')
    for key in 'width step plating h er tol margin z0'.split():ap.add_argument('--'+key,type=float)
    ap.add_argument('--maxpass',type=int)
    ap.add_argument('--order',choices=('First','Second','Third'))
    ap.add_argument('--freq',type=float,nargs='+')
    opts=vars(ap.parse_args())
    paths=opts.pop('geometry')
    d=opts.pop('dest')
    suffix=opts.pop('suffix')
    d.mkdir(parents=True,exist_ok=True)
    for path in paths:
        build(path,d/(path.name.removesuffix('.geo.json')+suffix+'.json'),**{k:v for k,v in opts.items() if v is not None})
