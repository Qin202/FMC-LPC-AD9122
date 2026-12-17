"""Minimum edge distances from the whole IOUT1_P copper to C89.2 and its return via."""
from argparse import ArgumentParser
from pathlib import Path
import csv
from shapely.geometry import Point
from shapely import shortest_line
from artwork import artwork, merge, parts

DOC = Path(__file__).resolve().parents[2]/'docs'
FIELDS = 'revision net target gap_mm trace_x_mm trace_y_mm target_x_mm target_y_mm'.split()


def measure(gerber, tag):
    with (DOC/'ground/pins.csv').open(encoding='utf-8-sig') as f:
        pins = {p['ref']+'.'+p['pin']: Point(float(p['x_mm']),float(p['y_mm']))
                for p in csv.DictReader(f)}
    with (DOC/'vias.csv').open(encoding='utf-8-sig') as f:
        holes = [Point(float(r['x_mm']),float(r['y_mm'])) for r in csv.DictReader(f) if r['net']=='GND']
    ground = pins['C89.2']
    via = min(holes, key=ground.distance)
    layer = artwork(gerber,'GTL')
    islands = parts(merge(poly for group in layer.values() for poly in group))

    def which(shapes, p):
        copper, = [g for g in shapes if g.contains(p)]
        return copper

    pos = which(islands,pins['C120.1'])
    assert pos.contains(pins['U1.67']) and pos.contains(pins['R11.1'])
    assert which(islands, ground).contains(via)
    objects = [('C89.2',which(layer['Pad'],ground)), ('C89_GND_via',which(layer['Via'],via))]
    for name, target in objects:
        line = shortest_line(pos,target)
        x,y = line.coords
        yield [tag,'IOUT1_P',name,round(line.length,7),*(round(t,6) for t in (*x,*y))]


if __name__=='__main__':
    parser = ArgumentParser()
    parser.add_argument('gerber',type=Path)
    parser.add_argument('--prior',type=Path)
    args = parser.parse_args()
    rows = list(measure(args.prior,'before')) if args.prior else []
    rows.extend(measure(args.gerber,'after'))
    with (DOC/'ground/c89_clearance.csv').open('w',encoding='utf8',newline='') as f:
        csv.writer(f,lineterminator='\n').writerows([FIELDS, *rows])
    for row in rows:
        print(*row[:4])
