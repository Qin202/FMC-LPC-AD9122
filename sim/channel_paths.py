"""Series copper from each DAC pad via the filter and amplifier to its SMA pad."""
from collections import defaultdict
import csv
import math
from pathlib import Path
from ground.trace_geometry import read_traces, trace_length

DOC = Path(__file__).resolve().parents[1] / 'docs'
# Index by LMH6702 input polarity. The second DAC pair is wired with reversed polarity.
PATHS = {
    (1, '+'): 'U1.67 R11.1 C120.1 L5 L7 R13 U2.3 R16 J2.5',
    (1, '-'): 'U1.66 R10.1 C120.2 L4 L6 R12 U2.4 R16 J2.5',
    (2, '+'): 'U1.59 R21.1 C123.1 L9 L11 R23 U3.3 R26 J3.5',
    (2, '-'): 'U1.58 R20.1 C123.2 L8 L10 R22 U3.4 R26 J3.5',
}
FIELDS = ('channel arm series_taps dac_to_shunt_mm shunt_to_c_mm c_to_l_mm '
          'dac_to_l_mm l_to_l_mm l_to_r_mm r_to_amp_mm dac_to_amp_mm '
          'amp_to_r_mm r_to_sma_mm amp_to_sma_mm total_mm').split()


def measure(doc=DOC):
    with (doc/'ground/pins.csv').open(encoding='utf-8-sig') as f:
        pads = {p['ref']+'.'+p['pin']: (p['net'], (float(p['x_mm']), float(p['y_mm'])))
                for p in csv.DictReader(f)}
    edges = defaultdict(lambda: defaultdict(list))
    for t in read_traces(doc):
        if t['layer'] != '1':
            continue
        u, v = [(float(t['x'+side]), float(t['y'+side])) for side in '12']
        length = trace_length(t)
        edges[t['net']][u].append((v, length))
        edges[t['net']][v].append((u, length))

    def route(start, end):
        net, p = pads[start]
        n, q = pads[end]
        assert net == n and net, (start, end, net, n)
        g = edges[net]
        # Pin CSV and legacy straight routes have different coordinate precision.
        # The 1 um tolerance applies only to pad-centre identification, never to joins.
        def terminal(xy):
            hits = [u for u in g if math.dist(u, xy) < .001]
            assert len(hits) == 1, (net, xy, hits)
            return hits[0]
        a, b = terminal(p), terminal(q)
        paths, stack = [], [(a, {a}, 0.)]
        while stack:
            u, visited, dist = stack.pop()
            if u == b:
                paths.append(dist)
                continue
            for v, length in g[u]:
                if v not in visited:
                    stack.append((v, visited | {v}, dist+length))
        assert len(paths) == 1, (start, end, paths)
        return paths[0]

    rows = []
    for (ch, side), seq in PATHS.items():
        dac, shunt, cap, l1, l2, rin, amp, rout, sma = seq.split()
        a = route(dac, shunt)
        b = route(shunt, cap)
        c = route(cap, l1+'.1')
        d = route(l1+'.2', l2+'.1')
        e = route(l2+'.2', rin+'.1')
        f = route(rin+'.2', amp)
        h = route(amp.split('.')[0]+'.1', rout+'.1')
        k = route(rout+'.2', sma)
        front = a+b+c+d+e+f
        values = [a, b, c, a+b+c, d, e, f, front, h, k, h+k, front+h+k]
        rows.append([ch, side, seq, *(round(x, 7) for x in values)])
    return rows


if __name__ == '__main__':
    with (DOC/'channel_paths.csv').open('w', encoding='utf8', newline='') as f:
        csv.writer(f, lineterminator='\n').writerows([FIELDS, *measure()])
