"""DC plane spreading between ideal via lands, from the positive power pours.

The square-grid conductances include only the inner foil. No regulator, barrel,
current sharing through top copper, or capacitor ESR is represented here.
"""
from pathlib import Path
from argparse import ArgumentParser
import csv
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import splu
from scipy.ndimage import label
import shapely as sh
from shapely.geometry import Point
from artwork import parts, planes, merge
from extract import drills

source={
    'B5V0':[(46.95,28.55),(46.95,27.73)],
    'B2V4':[(46.95,11.55),(46.95,10.73)],
    'VEE':[(53.64,43.15)], 'VCC_A':[(46.79,48.90)],
    'PLL_3V3':[(15.35,34.81)], 'CLK_1V8':[(15.35,43.34)],
    'DIG_1V8':[(47.8,23.19)], 'ANA_3V3':[(47.8,40.14)],
    'VIN_12V':[(49.95164,-6.14),(52.45608,-6.14)]
}
rho_mohm=1e3/(58e6*15.2e-6)

def domains(folder):
    vv=drills(folder/'vias.csv')
    found={}
    for file_layer,pcb in [('G2','L3'),('G3','L4')]:
        for g in planes(folder/'fabcheck.zip',file_layer):
            sh.prepare(g)
            vias=[(a,b,n,k) for a,b,n,d,k in vv if g.contains(Point(a,b))]
            net,={n for a,b,n,k in vias}
            src=source[net]
            sink=sorted([(a,b) for a,b,n,k in vias if (a,b) not in src])
            assert len(sink)+len(src)==len(vias) and len(sink)
            metal=merge([g]+[Point(x,y).buffer(k/2,quad_segs=32) for x,y,n,k in vias])
            assert metal.geom_type=='Polygon'
            assert (pcb,net) not in found
            found[pcb,net]=(metal,src,sink)
    assert len(found)==10
    return found

def calculate(domain,h):
    metal,src,sink=domain
    xmin,ymin,xmax,ymax=metal.bounds
    x=np.arange(np.floor(xmin/h)-1,np.ceil(xmax/h)+2)*h
    y=np.arange(np.floor(ymin/h)-1,np.ceil(ymax/h)+2)*h
    sh.prepare(metal)
    mask=sh.contains_xy(metal,x[None,:],y[:,None])
    # Ignore isolated pixels only after verifying that every electrode belongs
    # to the same connected sheet. Each terminal covers a 0.37 mm diameter.
    components,count=label(mask)
    ids=np.full(mask.shape,-1,np.int32)
    joined=set()
    for k,(a,b) in zip([0]*len(src)+list(range(1,len(sink)+1)),src+sink):
        iy,ix=np.nonzero((x[None,:]-a)**2+(y[:,None]-b)**2<=.185**2)
        assert len(ix)>=6 and (ids[iy,ix]<0).all()
        joined.update(components[iy,ix].tolist())
        ids[iy,ix]=k
    assert len(joined)==1 and 0 not in joined,('open grid',h,sink,joined)
    ok=(components==next(iter(joined)))
    ix=ok&(ids<0)
    ids[ix]=np.arange(ix.sum())+len(sink)+1
    ii=np.concatenate([ids[:-1,:].ravel(),ids[:,:-1].ravel()])
    jj=np.concatenate([ids[1:,:].ravel(),ids[:,1:].ravel()])
    select=(ii>=0)&(jj>=0)&(ii!=jj)
    a,b=ii[select],jj[select]
    matrix=sparse.coo_matrix((np.ones(len(a)),(a,b)),shape=(ids.max()+1,)*2).tocsr()
    lap=sparse.csgraph.laplacian(matrix+matrix.T)
    # Node 0 is the reference terminal. One ampere from each sink to
    # the complete source group, one injection per right hand side.
    sub=lap.tocsr()[1:,1:].tocsc()
    rhs=np.zeros((sub.shape[0],len(sink)))
    rhs[:len(sink)]=np.eye(len(sink))
    vol=splu(sub,permc_spec='MMD_AT_PLUS_A').solve(rhs)
    assert abs(sub@vol-rhs).max()<1e-7
    port=vol[:len(sink)]*rho_mohm
    assert np.allclose(port,port.T) and np.linalg.eigvalsh(port).min()>0
    return np.diag(port)

def measure(folder,pitches):
    output={}
    for key,domain in sorted(domains(folder).items()):
        g,src,sink=domain
        eroded=parts(g.buffer(-.10))
        connected=any(all(land.contains(Point(a,b)) for a,b in src+sink) for land in eroded)
        results=[calculate(domain,p) for p in pitches]
        for pi,(a,b) in enumerate(sink):
            output[(*key,a,b)]=[g.area,int(connected),*[v[pi] for v in results]]
        print(*key,'sinks',len(sink),'Rmax_mOhm',round(float(max(results[-1])),4),'erosion',connected,flush=True)
    return output

def compare(pre,post,dst,pitches=(.10,.05)):
    earlier=measure(pre,pitches)
    later=measure(post,pitches)
    moved={('DIG_1V8',30.59,21.64):(30.59,22.0),('DIG_1V8',33.45,24.14):(33.30,23.98),
           ('PLL_3V3',9.62,12.92):(10.85008,14.68)}
    rows=[]
    for (l,n,x,y),(a,c,r1,r2) in earlier.items():
        u,v=(x,y) if (l,n,x,y) in later else moved[n,x,y]
        b,d,t1,t2=later.pop((l,n,u,v))
        vals=[x,y,u,v,a,b,c,d,r1,t1,r2,t2,t2-r2,100*(t2/r2-1)]
        rows.append([l,n,*[round(float(z),6) for z in vals]])
    assert not later
    with dst.open('w',encoding='utf-8',newline='') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow(['layer','net','old_x_mm','old_y_mm','x_mm','y_mm','old_area_mm2','area_mm2',
                    'old_erosion_ok','erosion_ok',*[s+str(p)+'mm_mOhm' for p in pitches for s in ('old_','new_')],
                    'change_mOhm','change_pct'])
        w.writerows(rows)
if __name__=='__main__':
    parser=ArgumentParser()
    for name in ('pre','post','dst'):parser.add_argument(name,type=Path)
    parser.add_argument('--pitches',type=float,nargs=2,default=[.1,.05])
    args=parser.parse_args()
    compare(**vars(args))
