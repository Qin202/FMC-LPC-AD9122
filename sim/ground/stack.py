"""Build stack cross-checks from 6 real, clipped copper layers and plated barrels.

The supply and bypass ports bridge the actual adjacent pads on top. In contrast,
the GND probes bridge the dielectric below the contact and have no shared node.
All contacts are finite; no component internals are present.
"""
from pathlib import Path
import sys, argparse, json, csv, hashlib, math
from model import Model,nums
# x_min, x_max, y_min, y_max. Top probe entries: axis of the gap, fixed position, GND, VCC.
cuts={
    'DV30':([26.60,32.79,16.50,24.20],['U1.30'],{'U1.29-30':['x',20.45,30.63,30.37],'C82':['y',30.249,18.10,18.50]}),
    'DV44':([30.83,38.46,22.88,26.84],['U1.44'],{'U1.43-44':['y',34.50,24.58,24.32],'C83':['x',24.201,36.85,36.45]}),
    'AV56':([29.06,36.82,26.45,35.35],['U1.56','U1.61'],{'U1.57-56':['x',30.45,33.13,32.87],'C92':['y',33.05,32.80,32.40]}),
    'AV64':([25.97,31.89,26.50,35.24],['U1.64'],{'U1.65-64':['x',30.45,29.13,28.87],'C91':['y',28.75,32.80,32.40]}),
    'CV4':([21.50,28.30,24.84,31.04],['U1.4'],{}),
}
zs=[(.0994,.1344),(-.0152,0),(-.5804,-.5652),(-.7044,-.6892),(-1.2696,-1.2544),(-1.404,-1.369)]
layers=['GTL','G1','G2','G3','G4','GBL']
def check_paths(g):
    """Fail if the window truncates a return or separates power terminals."""
    from shapely.geometry import Point, Polygon
    pads=[[Polygon(c[0],c[1:]) for c in layer] for layer in g['bodies']]
    labels={(k,i):{(k,i)} for k,layer in enumerate(pads) for i in range(len(layer))}
    for x,y,d,indices in g['barrels']:
        nodes=set().union(*(labels[t] for t in enumerate(indices)))
        for node in nodes:labels[node]=nodes
    def find(k,pt):
        i,=[j for j,p in enumerate(pads[k]) if p.contains(Point(pt))]
        return labels[k,i]
    ref=find(1,next(iter(g['ground'].values())))
    for pin,pt in g['ground'].items():
        assert ref==find(1,pt)==find(0,pt),('ground return truncated',pin)
    source=None
    for pin,pt in g.get('vertical_supply',{}).items():
        assert find(1,pt)==ref,('reference',pin)
        rail=find(0,pt)
        assert ref!=rail and (source is None or source==rail),('supply',pin)
        assert any(k==3 for k,j in rail),('supply via missing',pin)
        source=rail
    for pin,(axis,fixed,a,b) in g['supply'].items():
        def edge(t):return (t,fixed) if axis=='x' else (fixed,t)
        assert find(0,edge(a))==ref,('bypass return truncated',pin)
        rail=find(0,edge(b))
        assert ref!=rail and (source is None or source==rail),('supply',pin)
        assert any(k==3 for k,j in rail),('supply via missing',pin)
        source=rail

def extract(src,dest,tag,sels):
    import shapely as sh
    from shapely.geometry import box,Point,Polygon
    from artwork import parts, artwork,merge
    from extract import contours,drills
    vv=drills(src/'vias.csv')
    probes=json.loads(Path(__file__).with_name('probes.json').read_text())['DAC']
    groups= {name:[] for name in sels}
    for layer in layers:
        art=artwork(src/'fabcheck.zip',layer)
        metal=[g for gs in art.values() for g in gs]
        tree=sh.STRtree(metal)
        for name in sels:
            x,u,y,v=cuts[name][0]
            window=box(x,y,u,v)
            g=merge(metal[i] for i in tree.query(window)).intersection(window)
            # Suppress only microscopic edge fragments left when clipping a trace.
            defs=[contours(o,t=.008) for o in parts(g) if o.area>.002 and not o.buffer(-.008).is_empty]
            groups[name].append(defs)
    for name in sels:
        ext,keys,supply=cuts[name]
        x,u,y,v=ext
        w=box(x,y,u,v)
        bodies=groups[name]
        targets=[]
        for a,b,n,d,k in vv:
            p=Point(a,b)
            if not w.contains(p):continue
            if w.boundary.distance(p)<.24:raise ValueError(('edge',name,a,b,n))
            ids=[]
            for i,section in enumerate(bodies):
                hits=[j for j,cont in enumerate(section) if Polygon(cont[0],cont[1:]).contains(p.buffer(.182))]
                if len(hits)!=1:raise ValueError(('barrel alignment',name,a,b,n,i,hits))
                ids.append(hits[0])
            targets.append([a,b,d,ids])
        ground={k:probes[k] for k in keys}
        extra={}
        if name=='TCXO':
            with (src/'pins.csv').open(encoding='utf-8-sig') as f:
                locations={r['ref']+'.'+r['pin']:[float(r['x_mm']),float(r['y_mm'])] for r in csv.DictReader(f)}
            ground={k:locations[k] for k in ('Y1.2','C40.2')}
            extra['vertical_supply']={k:locations[k] for k in ('Y1.4','C40.1')}
        pads=merge(Polygon(cont[0],cont[1:]) for cont in bodies[0])
        for axis,fixed,a,b in supply.values():
            for t in (a,b):
                loc=Point(t,fixed) if axis=='x' else Point(fixed,t)
                assert pads.contains(loc.buffer(.012))
        data=dict(extents=ext,ground=ground,supply=supply,bodies=bodies,barrels=targets,**extra)
        check_paths(data)
        print(name,'via count',len(targets),'solids',[len(q) for q in bodies],'vertices',sum(len(r) for part in bodies for item in part for r in item))
        path=dest/(tag+'_'+name+'.stack.json')
        if path.exists():assert json.loads(path.read_text())==data
        else:path.write_text(json.dumps(data,separators=(',',':'))+'\n',encoding='utf8')

def contact(m,i,axis,p,ground,supply,width=.18):
    # Both terminal edges are supported by small pads on the copper top face.
    picks=[]
    z=zs[0][1]
    for label,t,sign in [('G',ground,1),('V',supply,-1)]:
        name='Lip'+label+str(i)
        q=t+sign*math.copysign(.028,ground-supply)
        tip=sorted([q,t]);long=[p-width/2,p+width/2]
        limits=tip+long if axis=='x' else long+tip
        m.brick(name,*limits,z,z+.006)
        coord=nums(t,p,z+.006) if axis=='x' else nums(p,t,z+.006)
        picks.append((name,coord))
    m.add('Top contact '+str(i),'\n'.join(f'Pick.PickEdgeFromPoint "board:{s}", {q}' for s,q in picks)+f'''
With DiscreteFacePort
.Reset
.PortNumber "{i}"
.Type "SParameter"
.Impedance "5"
.SetP1 "True", {picks[0][1]}
.SetP2 "True", {picks[1][1]}
.LocalCoordinates "False"
.InvertDirection "False"
.CenterEdge "True"
.Monitor "False"
.Create
End With''')
def material(m,name,dk):
    m.obj('Material',name,f'''.Name "{name}"
.Type "Normal"
.Epsilon "{dk}"
.Mue "1"
.Tand "0.018"
.TandFreq "1000"
.TandGiven "True"
.Colour 0.42,0.64,0.45''')
def build(src,job,freq=(100,200,500,1000,2000),tol=.004,maxpass=8,plating=.020,width=.18):
    data=src.read_bytes()
    g=json.loads(data)
    check_paths(g)
    m=Model(g['extents'])
    assert m.hist[3][0]=='Reference'
    m.hist.pop(3)
    material(m,'Core',4.6)
    material(m,'PP2116',4.4)
    ext=g['extents']
    # Each inner copper foil is embedded in the adjacent dielectric.
    # Dielectric interfaces are the z origin below L1 and the lower face
    # of each inner foil. The small etch gaps are filled instead of left as air.
    for k,mat in [(1,'Core'),(2,'PP2116'),(3,'Core'),(4,'PP3313')]:
        z0=zs[k+1][1]
        z1=zs[k][1]
        m.brick('Diel'+str(k),*ext,z0,z1,mat=mat)
    def metal(i,j):return 'L%d_p%d'%(i+1,j)
    for i,section in enumerate(g['bodies']):
        z0,z1=zs[i]
        for j,cont in enumerate(section):
            target=metal(i,j)
            m.polygon(target,cont[0],z0,z1)
            for slot,ps in enumerate(cont[1:]):
                tool='Slot'+target+'_'+str(slot)
                m.polygon(tool,ps,z0-.01,z1+.01)
                m.cut(target,tool)
            if 0<i<5:m.add('Embed '+target,f'Solid.Insert "board:Diel{i}", "board:{target}"')
    for idx,(x,y,d,ids) in enumerate(g['barrels']):
        for i,j in enumerate(ids):
            z0,z1=zs[i]
            target=metal(i,j)
            tool='Hole%d_%d'%(idx,i)
            m.cyl(tool,x,y,d/2,z0-.01,z1+.01)
            m.cut(target,tool)
        for k in range(5):
            b=zs[k+1][1];t=zs[k][0]
            nm='Gap%d_%d'%(idx,k)
            m.cyl(nm,x,y,d/2+plating,b-.005,t+.005)
            m.cut('Dielectric' if k==0 else 'Diel'+str(k),nm)
            m.cyl('Barrel%d_%d'%(idx,k),x,y,d/2+plating,b,t,d/2)
    vertical={**g['ground'],**g.get('vertical_supply',{})}
    for i,(ref,(x,y)) in enumerate(vertical.items(),1):
        m.face(i,x,y,vertical=ref in ['U1.4','U1.44'],width=width)
    for i,args in enumerate(g['supply'].values(),1+len(vertical)):
        contact(m,i,*args,width=width)
    m.setup(freq=freq,tol=tol,maxpass=maxpass)
    # Group operations for a manageable history tree.
    hist=m.hist; m.hist=[]
    for i in range(0,len(hist),18):
        chunk=hist[i:i+18]
        m.add(str(i)+' '+chunk[0][0],' \n'.join(cmd for title,cmd in chunk))
    if job.exists():raise FileExistsError(job)
    m.store(job,ports={**vertical,**g['supply']},Z0=5,geometry_sha256=hashlib.sha256(data).hexdigest(),frequencies_MHz=list(freq),target_deltaS=tol,contact_width_mm=width,lip_mm=.006,plating_mm=plating)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('tag')
    ap.add_argument('names',nargs='*')
    ap.add_argument('--src',type=Path)
    ap.add_argument('--dest',type=Path,default=Path('local/ground'))
    ap.add_argument('--geometry',type=Path)
    ap.add_argument('--suffix',default='')
    ap.add_argument('--tol',type=float,default=.004)
    ap.add_argument('--maxpass',type=int,default=8)
    args=ap.parse_args()
    use=args.names or list(cuts)
    cuts['TCXO']=([7.45,14.38,10.72,15.66],[],{})
    args.dest.mkdir(exist_ok=True,parents=True)
    if args.src:extract(args.src,args.dest,args.tag,use)
    for name in use:
        stem=args.tag+'_'+name
        freq=(20,100,200,500,1000,2000) if name=='TCXO' else (100,200,500,1000,2000)
        if name=='TCXO' and args.tag=='h25':
            freq=(20,25,50,100,200,500,1000,2000)
        build((args.geometry or args.dest)/(stem+'.stack.json'),args.dest/(stem+args.suffix+'.json'),tol=args.tol,maxpass=args.maxpass,freq=freq)
