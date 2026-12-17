"""Read TCXO geometry from each version's LCEDA CSV files, optionally with G4 artwork."""
from pathlib import Path
from argparse import ArgumentParser
import csv
from shapely.geometry import Point, LineString, box
from shapely.ops import unary_union
from artwork import artwork, merge
from trace_geometry import read_traces, trace_length, points


def rows(file):
    with file.open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def measure(folder, archive=None):
    routes = read_traces(folder)
    pins = {p["ref"]+"."+p["pin"]: Point(float(p["x_mm"]),float(p["y_mm"]))
            for p in rows(folder/"pins.csv")}
    coord = {r["ref"]: (float(r["x_mm"]),float(r["y_mm"])) for r in rows(folder/"placement.csv")}
    vias = rows(folder/"vias.csv")
    gnd = [Point(float(v["x_mm"]),float(v["y_mm"])) for v in vias if v["net"]=="GND"]
    def segments(net):
        for r in routes:
            if r["net"]!=net:
                continue
            yield (LineString(list(points(r))),
                   float(r["width_mm"]),int(r["layer"]))
    out = {}
    for net in ("XO","XOD","OSC_P","OSC_N","CP2","LF2","PLL_CS_N","PLL_RST"):
        chain = list(segments(net))
        assert chain
        out[net+"_total_mm"] = sum(trace_length(r) for r in routes if r["net"]==net)
        if not net.startswith("PLL_"):
            assert all(l==1 for line,w,l in chain)
            assert all(v["net"]!=net for v in vias)
    # Determine the divider branch by pad proximity instead of segment orientation.
    side, = [line for line,w,l in segments("XOD") if line.distance(pins["R41.1"]) < .003]
    out["R41_branch_mm"] = side.length
    out["XO_series_mm"] = out["XO_total_mm"]+out["XOD_total_mm"]-side.length
    xs = [pins[k].x for k in ("Y1.3","R40.1","R40.2","C41.1","C41.2")]
    out["path_pad_x_spread_mm"] = max(xs)-min(xs)
    x,y = coord["Y1"]
    # Use the conservative placement rectangle, which includes the copper lands.
    region = box(x-1.65,y-1.30,x+1.65,y+1.30)
    for net in ("PLL_CS_N","PLL_RST"):
        copper = unary_union([ln.buffer(w/2) for ln,w,l in segments(net)])
        out[net+"_under_Y1_mm2"] = region.intersection(copper).area
        out[net+"_Y1_projected_clearance_mm"] = region.distance(copper)
    cvia = min(gnd,key=pins["C40.2"].distance)
    # In this footprint both local Y1 ground fanouts fit inside 1.35 mm.
    yvias = [v for v in gnd if v.distance(pins["Y1.2"])<1.35]
    assert yvias and cvia not in yvias
    out["Y1_local_via_count"] = len(yvias)
    out["C40_to_Y1_via_spacing_mm"] = min(cvia.distance(v) for v in yvias)
    if archive:
        reference = merge(s for group in artwork(archive,"G4").values() for s in group)
        # L6 is layer ID 2. Limit the comparison to this straight section only.
        zone = box(8,11,9.7,15.5)
        track = unary_union([ln.buffer(w/2) for ln,w,l in segments("M2C_N") if l==2]).intersection(zone)
        assert abs(track.area-.15*4.5)<1e-6 and reference.covers(track)
        out["M2C_N_local_L5_edge_clearance_mm"] = track.distance(reference.boundary)
    return out


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("before",type=Path)
    parser.add_argument("after",type=Path)
    parser.add_argument("out",type=Path)
    args=parser.parse_args()
    a,b = [measure(d,d/"fabcheck.zip") for d in (args.before,args.after)]
    assert a.keys()==b.keys()
    args.out.parent.mkdir(exist_ok=True,parents=True)
    with args.out.open("w",encoding="utf8",newline="") as f:
        w=csv.writer(f,lineterminator="\n")
        w.writerow(["metric","before","after"])
        for k in a:
            w.writerow([k,round(a[k],7),round(b[k],7)])
