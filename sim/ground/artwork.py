"""Copper reader for the specific, positive-polarity LCEDA Pro RS274X export.

Requires shapely >=2.1. Coordinates in mm, fixed X45Y45. Reject unknown artwork
instead of silently losing strokes or planes. The reader does not handle general Gerber.
"""
from pathlib import Path
from math import atan2, hypot, cos, sin, dist, sqrt, pi, ceil
from zipfile import ZipFile
import re
import shapely as sh
from shapely.geometry import Point, Polygon, LineString, box
from shapely.affinity import translate

def _arc(start,end,ij,direction,tol=.0003):
    x0,y0=start
    x,y=end
    i,j=ij
    cx,cy=x0+i,y0+j
    r=hypot(i,j)
    assert abs(r-hypot(x-cx,y-cy))<.0001
    a,b=atan2(-j,-i),atan2(y-cy,x-cx)
    angle=(direction*(b-a))%(2*pi)
    if start==end: angle=2*pi
    count=max(2,ceil(angle*sqrt(r/(8*tol))))
    for k in range(1,count):
        t=a+direction*k*angle/count
        yield (cx+r*cos(t),cy+r*sin(t))
    yield end

def _aperture(spec,macros):
    if spec in macros:return macros[spec],None
    kind,values=spec.split(',')
    x,*rest=[float(t)/2 for t in values.split('X')]
    if kind=='C' and not rest:return Point(0,0).buffer(x,quad_segs=32),x
    y,=rest
    if kind=='R':return box(-x,-y,x,y),None
    if kind=='O':
        r=min(x,y)
        return LineString([(-x+r,-y+r),(x-r,y-r)]).buffer(r,quad_segs=24),None
    raise ValueError('Unsupported aperture '+spec[:30])

def merge(gs):
    return sh.union_all(list(gs),grid_size=.00001)
def parts(g):
    return [p for p in sh.get_parts(g) if p.geom_type=='Polygon' and p.area>1e-7]
def artwork(archive,layer):
    """Return individual objects per section. Copper includes region AND perimeter strokes."""
    with ZipFile(archive) as f:
        name,=[x for x in f.namelist() if x.endswith('.'+layer)]
        lines=f.read(name).decode('utf8').splitlines()
    assert '%FSLAX45Y45*%' in lines and '%MOMM*%' in lines
    macros={};aps={};out={};region=False;group=None;pen=None;pt=None;points=[]
    for line in lines:
        if not line or line in ('%MOMM*%','%FSLAX45Y45*%','G75*','M02*','%LPD*%'):continue
        if line.startswith('G04'):
            if line.endswith(' Start*'):
                group=line[4:-7]
                out.setdefault(group,[])
            if line.endswith(' End*'):group=None
            continue
        if line.startswith('%AM'):
            a,b=line[3:-2].split('*')
            k,e,n,*vs=b.split(',')
            assert (k,e)==('4','1') and len(vs)==2*int(n)+3 and float(vs[-1])==0
            vv=list(map(float,vs[:-1]))
            macros[a]=Polygon(zip(vv[::2],vv[1::2]))
            continue
        if line.startswith('%ADD'):
            ap,spec=re.fullmatch(r'%ADD(\d+)(.*?)\*%',line).groups()
            aps[ap]=_aperture(spec,macros)
            continue
        if line.startswith('G54D'):
            pen=aps[line[4:-1]]
            continue
        if group is None:raise ValueError('Unlabelled data '+line[:40])
        if line=='G36*':
            assert not region
            region=True;points=[]
            continue
        if line=='G37*':
            assert region and dist(points[0],points[-1])<.00005
            out[group].append(Polygon(points).buffer(0))
            region=False
            continue
        m=re.fullmatch(r'G0([123])X(-?\d+)Y(-?\d+)(?:I(-?\d+)J(-?\d+))?D0([123])\*',line)
        if not m: raise ValueError('Unrecognized artwork '+line[:40])
        kind,x,y,i,j,d=m.groups()
        end=(int(x)/1e5,int(y)/1e5)
        if d=='3':
            assert not region and pen and kind=='1'
            out[group].append(translate(pen[0],*end))
        elif d=='2':
            if region:
                assert not points
                points.append(end)
        else:
            path=[pt,end] if kind=='1' else [pt,*_arc(pt,end,(int(i)/1e5,int(j)/1e5),1 if kind=='3' else -1)]
            if region:points.extend(path[1:])
            else:
                assert pen and pen[1] is not None
                out[group].append(LineString(path).buffer(pen[1],quad_segs=20))
        pt=end
    assert not region and group is None
    return out
def planes(archive,layer):
    assert layer in ('G1','G2','G3','G4')
    return parts(merge(artwork(archive,layer)['Copper']))
def top(archive):
    return merge(p for group in artwork(archive,'GTL').values() for p in group)
if __name__=='__main__':
    import sys
    for layer in ['GTL','G1','G2','G3','G4','GBL']:
        g=artwork(sys.argv[1],layer)
        print(layer,{k:len(v) for k,v in g.items()})
        if 'Copper' in g:
            print('plane mm2',sorted(round(p.area,3) for p in parts(merge(g['Copper']))))
