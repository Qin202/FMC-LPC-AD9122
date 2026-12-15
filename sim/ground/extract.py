"""Extract the positive ground artwork at the probe locations without a private library."""
from pathlib import Path
import json, csv, argparse
import shapely as sh
from shapely.geometry import Polygon, box, Point
from shapely.geometry.polygon import orient
from artwork import top, planes, parts, merge
here=Path(__file__).resolve().parent
def contours(g,t=.006):
    h=sh.set_precision(g.simplify(t),.001)
    assert h.geom_type=='Polygon' and h.is_valid
    h=orient(h,1)
    def coords(r):
        return [[round(x,3),round(y,3)] for x,y in r.coords]
    return [coords(h.exterior)]+[coords(r)[::-1] for r in h.interiors if Polygon(r).area>.0005]
def drills(path):
    with open(path,encoding='utf-8-sig') as f:
        return [(float(r['x_mm']),float(r['y_mm']),r['net'],float(r['hole_mm']),float(r['diameter_mm'])) for r in csv.DictReader(f)]
def clip(gnd,layer,vias,ports,extent=None,margin=1.6):
    copper=[]
    for name,pt in ports.items():
        p=Point(pt)
        assert layer.contains(p) and layer.boundary.distance(p)>.10,('reference',name)
        if not any(g.contains(p) for g in copper):
            gs=[g for g in gnd if g.contains(p)]
            assert len(gs)==1,(name,len(gs))
            copper.append(gs[0])
    x,y,u,v=merge(copper).bounds
    if extent is None:
        extent=[round(x-margin,3),round(u+margin,3),round(y-margin,3),round(v+margin,3)]
    x,u,y,v=extent
    w=box(x-.1,y-.1,u+.1,v+.1)
    aperture=w.difference(layer)
    cuts=[q for q in parts(aperture) if q.area>.002 and q.intersects(box(x,y,u,v))]
    barrels=[]
    for k,g in enumerate(copper):
        for a,b,n,d,h in vias:
            p=Point(a,b)
            if not g.contains(p):continue
            assert n=='GND',(n,a,b)
            assert g.boundary.distance(p)>.18 and layer.contains(p.buffer(.18)),('annulus',n,a,b)
            for name,pt in ports.items():
                assert p.distance(Point(pt))>d/2+.135,('probe over via',name,a,b)
            barrels.append([k,round(a,4),round(b,4),d])
        assert any(z[0]==k for z in barrels),('unreturned',k)
    assert box(x,y,u,v).contains(merge(copper))
    return dict(extents=extent,ports=ports,metal=[contours(g) for g in copper],
                openings=[contours(g,.009) for g in cuts],vias=barrels)
def reference(zipfile,vias,layer='G1'):
    ref,=planes(zipfile,layer)
    sh.prepare(ref)
    assert all(ref.contains(Point(x,y))==(n=='GND') for x,y,n,*_ in vias)
    # A via flash may extend from solid ground into an adjoining clearance.
    # Keep its copper disk, the bore and barrel are made by the field model.
    return merge([ref]+[Point(x,y).buffer(od/2,quad_segs=32) for x,y,n,d,od in vias
                         if n=='GND' and ref.boundary.distance(Point(x,y))<od/2])
def generate(zipfile,viafile,out,tag,baseline=None,selected=None,pinfile=None):
    probes=json.loads((here/'probes.json').read_text())
    if pinfile:
        with pinfile.open(encoding='utf-8-sig') as f:
            locations={r['ref']+'.'+r['pin']:[round(float(r['x_mm']),4),round(float(r['y_mm']),4)] for r in csv.DictReader(f)}
        for zone in ('REF','CLKS'):
            for pin in probes[zone]:
                if pin in ('Y1.2','C40.2','R41.2','C42.2'):
                    probes[zone][pin]=locations[pin]
    vias=drills(viafile)
    metal=parts(top(zipfile))
    ref=reference(zipfile,vias)
    out.mkdir(parents=True,exist_ok=True)
    for key,ports in probes.items():
        if selected and key not in selected:continue
        ext=None
        if baseline:ext=json.loads((out/(baseline+'_'+key+'.geo.json')).read_text())['extents']
        geo=clip(metal,ref,vias,ports,ext)
        path=out/(tag+'_'+key+'.geo.json')
        if path.exists():assert json.loads(path.read_text())==geo,path
        else:path.write_text(json.dumps(geo,separators=(',',':'))+'\n',encoding='utf8')
        print(key,len(ports),len(geo['vias']),len(geo['openings']))
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('zipfile',type=Path)
    ap.add_argument('viafile',type=Path)
    ap.add_argument('tag')
    ap.add_argument('--out',type=Path,default=Path('local/ground'))
    ap.add_argument('--baseline')
    ap.add_argument('--selected',nargs='+')
    ap.add_argument('--pinfile',type=Path)
    generate(**vars(ap.parse_args()))
