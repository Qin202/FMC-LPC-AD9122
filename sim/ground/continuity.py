"""Reconstruct nets from six positive copper layers, via locations and pad centres.

No electrical net names are taken from the Gerbers. The IPC-style check compares
the physical connected components to a separate pad and drill table. This does
not cover soldering defects, CAD library pin assignments or registration error.
"""
from pathlib import Path
from argparse import ArgumentParser
import csv
from collections import defaultdict
import shapely as sh
from shapely.geometry import Point
from artwork import artwork,merge,parts
from extract import drills

layers={1:'GTL',15:'G1',16:'G2',17:'G3',18:'G4',2:'GBL'}
def read(src):
    with src.open(encoding='utf-8-sig',newline='') as stream:
        return list(csv.DictReader(stream))
def write(dst,columns,rows):
    with dst.open('w',encoding='utf-8',newline='') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow(columns.split())
        w.writerows(rows)

def verify(archive,vias,pins,out):
    vv=drills(vias)
    pads=read(pins)
    coords=sh.points([(x,y) for x,y,*_ in vv])
    conductive={}
    zones={}
    # A bore is not a track. Remove the full drill disk from every layer
    # before joining all six lands at the plated circumference.
    cut=merge([p.buffer(d*.5,quad_segs=24) for p,(_,_,_,d,_) in zip(coords,vv)])
    by_layer={}
    for lid,layer in layers.items():
        art=artwork(archive,layer)
        solid=merge(obj for group in art.values() for obj in group)
        islands=parts(solid.difference(cut,grid_size=.00001))
        tree=sh.STRtree(islands)
        by_layer[lid]=(tree,islands)
        for index,geom in enumerate(islands):
            conductive[lid,index]={(lid,index)}
        if 'Copper' in art:
            for zone in parts(merge(art['Copper'])):
                items=sh.STRtree(coords).query(zone,predicate='contains').tolist()
                nets={vv[i][2] for i in items}
                assert len(nets)==1,(lid,nets)
                key=(next(iter(nets)),lid)
                assert key not in zones
                zones[key]=set(items)
        print(layer,len(islands),'islands',flush=True)
    assert len(zones)==12
    holes=[]
    for k,(x,y,net,d,od) in enumerate(vv):
        nails={}
        for lid,(tree,islands) in by_layer.items():
            area=coords[k].buffer(d/2+.02,quad_segs=24)
            i,=tree.query(area,predicate='intersects')
            assert islands[i].intersection(area).area>.90*3.14159*((d/2+.02)**2-(d/2)**2),(lid,x,y)
            nails[lid]=lid,int(i)
        holes.append(nails)
        group=set().union(*(conductive[key] for key in nails.values()))
        for node in group:conductive[node]=group
    def contact(lid,x,y):
        tree,gs=by_layer[lid]
        p=Point(x,y)
        # A pad centre within a drill is part of its annular ring.
        if cut.contains(p):
            i,=[i for i,(a,b,n,d,k) in enumerate(vv) if p.distance(coords[i])<d/2]
            return holes[i][lid]
        ids=tree.query(p,predicate='within')
        if len(ids)!=1:raise ValueError(('pad centre',lid,x,y,ids))
        return lid,int(ids[0])
    attached=defaultdict(set)
    nets=defaultdict(set)
    power=defaultdict(list)
    names=set()
    for pin in pads:
        name=pin['ref']+'.'+pin['pin']
        assert name not in names
        names.add(name)
        lid=int(pin['layer'])
        point=contact(lid,float(pin['x_mm']),float(pin['y_mm']))
        net=pin['net'] or 'NC/'+name
        root=min(conductive[point])
        attached[root].add(net)
        nets[net].add(root)
        if (net,15) in zones or (net,16) in zones or (net,17) in zones:
            power[net,point].append(name)
    for k,via in enumerate(holes):
        net=vv[k][2]
        root=min(conductive[via[1]])
        attached[root].add(net)
        nets[net].add(root)
    shorts=[v for v in attached.values() if len(v)>1]
    opens=[net for net,keys in nets.items() if len(keys)>1]
    assert not shorts and not opens,(shorts,opens)
    # Track power islands, including the front and back solder fingers of the SMA.
    # A feed may use an intermediate L3 link before it reaches the pour.
    rows=[]
    indirect=[]
    for (net,node),refs in sorted(power.items()):
        lid=node[0]
        root=conductive[node]
        direct={i for i,via in enumerate(holes) if via[lid]==node}
        assert direct and all(vv[i][2]==net for i in direct),(node,refs)
        targets=[(l,v) for (n,l),v in zones.items() if net==n and any(holes[i][l] in root for i in v)]
        assert targets,refs
        matches=[(layer,len(direct&v)) for layer,v in targets if v&direct]
        if not matches:
            indirect.append(refs)
            matches=[(layer,len(direct)) for layer,v in targets]
        for layer,count in matches:
            rows.append([net,layer,1,' '.join(sorted(refs)),count,lid,'direct' if any(v&direct for l,v in targets) else 'link'])
    report=[]
    for n,roots in sorted(nets.items()):
        if n.startswith('NC/'):continue
        root,=roots
        members=sorted(p['ref']+'.'+p['pin'] for p in pads if p['net']==n)
        report.append([n,len(members),sum(name==n for _,_,name,*_ in vv),len(conductive[root]),' '.join(members)])
    print('nets',len(report),'NC',len(nets)-len(report),'pads',len(pads),'via barrels',len(vv),'power pads',sum(map(len,power.values())),'links',indirect)
    assert len(names)==683 and len(report)==118
    assert (sum(r[1] for r in report)+len(nets)-len(report))==len(names)
    out.mkdir(parents=True,exist_ok=True)
    write(out/'power_connections.csv','net layer_id islands_reported pins_on_top_copper vias_to_zone pad_layer_id connection',sorted(rows))
    write(out/'copper_nets.csv','net pad_count via_count islands_across_layers pads',report)
if __name__=='__main__':
    p=ArgumentParser()
    for name in ('archive','vias','pins','out'):p.add_argument(name,type=Path)
    verify(**vars(p.parse_args()))
