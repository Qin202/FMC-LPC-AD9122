"""Paired L1/L2 models for this PCB. The intermediate amplifier circuit is solved in LTspice."""
from pathlib import Path
from argparse import ArgumentParser
import csv
import json
from shapely.geometry import Point, box
from artwork import artwork, merge, parts
from extract import contours, drills, reference
from build import build
from output_em import PORTS, out, repo

FREQUENCIES = [20,50,80,100,120,150,180,200,220,1000]
RESOLUTIONS = {'': .0015, '_fine': .0008}


def extract(gerber, folder):
    folder.mkdir(exist_ok=True, parents=True)
    via_list = drills(out/'vias.csv')
    layer = reference(gerber, via_list)
    polygons = parts(merge(p for group in artwork(gerber, 'GTL').values() for p in group))
    with (out/'ground/pins.csv').open(encoding='utf-8-sig') as stream:
        pins = {r['ref']+'.'+r['pin']: (float(r['x_mm']),float(r['y_mm'])) for r in csv.DictReader(stream)}

    def copper(p):
        poly, = (g for g in polygons if g.contains(Point(pins[p])))
        return poly

    for k in [1, 2]:
        for kind in ['io', 'sma']:
            keys = PORTS[k].split()
            if kind == 'sma':
                keys = keys[8:]
                signal = [copper(keys[0])]
                ground = [copper(f'J{k+1}.{s}') for s in (1,2)]
                bounds = ([15,26.7] if k==1 else [34.3,48]) + [52.4,65.6]
            else:
                keys = keys[:8]
                signal = [copper(p) for p in keys[:2]]
                ground = [copper(f'R{k}{s}.2') for s in (0,1)]
                # Include the nearest additional grounded area, even if its pad belongs to CH1.
                ground.append(copper('C89.2' if k==1 else 'R10.2'))
                bounds = ([22.5,32] if k==1 else [28,39.5]) + [28.8,40.2]
            ports = {p:[round(t,4) for t in pins[p]] for p in keys}
            for i,p in enumerate(keys):
                assert signal[i%len(signal)].contains(Point(pins[p]))
                assert layer.contains(Point(pins[p]))
            x,u,y,v = bounds
            area = box(x,y,u,v)
            cuts = [g for g in parts(box(x-.15,y-.15,u+.15,v+.15).difference(layer))
                    if g.area>.00016 and g.intersects(area)]
            barrels = []
            for idx,g in enumerate(signal+ground):
                assert area.contains(g)
                for a,b,n,d,_ in via_list:
                    if not g.contains(Point(a,b)):
                        continue
                    assert n=='GND' and idx>=len(signal)
                    barrels.append([idx, round(a,4), round(b,4), d])
                if idx>=len(signal):
                    assert any(p[0]==idx for p in barrels)
            ge = dict(extents=bounds,metal=[contours(g,.003) for g in signal]+[contours(g,.006) for g in ground],
                      openings=[contours(g,.006) for g in cuts],ports=ports,vias=barrels)
            name = folder/f'{kind}{k}.geo.json'
            with name.open('xb') as stream:
                stream.write(json.dumps(ge, separators=(',',':')).encode())


def jobs(folder, geometry):
    folder.mkdir(exist_ok=True, parents=True)
    mapping = {}
    for case in ['io1', 'io2', 'sma1', 'sma2']:
        path = geometry/(case+'.geo.json')
        for suffix, tol in RESOLUTIONS.items():
            label = case+suffix
            base = folder/label
            build(path, base.with_suffix('.json'), width=.16, z0=50, tol=tol,
                  maxpass=12, freq=FREQUENCIES)
            mapping[label] = [str(base),str(path)]
    (folder/'mapping.json').write_text(json.dumps(mapping), encoding='utf8')


if __name__ == '__main__':
    p = ArgumentParser()
    p.add_argument('folder',type=Path)
    p.add_argument('--gerber',type=Path)
    args = p.parse_args()
    source = repo/'geometry'
    if args.gerber:
        source = args.folder/'geometry'
        extract(args.gerber,source)
    jobs(args.folder,source)
