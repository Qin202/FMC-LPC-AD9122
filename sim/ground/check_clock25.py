"""Recompute the 25 MHz Y1 impedance and verify the frequency-plan subset."""
from pathlib import Path
from argparse import ArgumentParser
import csv
import numpy as np
from records import root, read
from metrics import write, value

base = root.parents[1]

def plan():
    with (base/'docs/lmk04828_25mhz.csv').open(encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    assert [int(r['address'],16) for r in rows] == list(range(0x160,0x169))
    a = bytes(int(r['value'],16) for r in rows)
    r = int.from_bytes(a[:2],'big')
    p = a[2] >> 5
    assert a[2] & 31 == 0  # active TCXO, no doubler, input band below 63 MHz
    cal = int.from_bytes(a[3:6],'big')
    n = int.from_bytes(a[6:9],'big')
    assert (r,p,cal,n)==(1,3,40,40)
    with (base/'design/BOM.csv').open(encoding='utf-8-sig') as f:
        bom = {x['ref']:x for x in csv.DictReader(f)}
    for ref,part,val in [('Y1','C55129624','25MHz'),('R40','C25117','470Ω'),('R41','C11702','1kΩ')]:
        assert (bom[ref]['lcsc'],bom[ref]['value'])==(part,val)
    assert bom['U4']['lcsc']=='C486052'
    vco = int(bom['Y1']['value'].removesuffix('MHz'))*p*n/r
    assert (vco,vco/3,vco/12)==(3000,1000,250)
    return vco

def evaluate():
    jobs = read(root/'clock25')
    terms = {'Y1.2':-1,'C40.2':1,'Y1.4':1,'C40.1':-1}
    rows = []
    for name, model in jobs.items():
        z, end = value(model,terms)
        assert end < .01 and model.last_change < .01
        assert model.delta < (.0015 if name.endswith('_fine') else .004)
        for f, loop in zip(model.freq,z):
            rows.append([name,int(f),abs(model.point('Y1.2',f))*1000,
                         loop.real*1000,loop.imag*1000,abs(loop)*1000,
                         int(model.passes),int(model.cells),model.delta,end*100])
    normal, fine = (r for r in rows if r[1]==25)
    assert abs(normal[5]/fine[5]-1)<.01
    print('25 MHz, fine mesh, Y1.2 and Y1/C40 (mOhm)',round(fine[2],4),round(fine[5],4))
    return rows

if __name__=='__main__':
    p=ArgumentParser()
    p.add_argument('--out',type=Path)
    dest=p.parse_args().out
    print('VCO (MHz)',plan())
    rows=evaluate()
    if dest:
        dest.mkdir(exist_ok=True,parents=True)
        write(dest,'clock25','case MHz Y1_2_mOhm loop_Re_mOhm loop_Im_mOhm loop_abs_mOhm passes cells delta_S loop_mesh_change_pct',rows)
