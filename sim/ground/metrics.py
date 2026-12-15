"""Derive the published point and loop measurements from the archived complex S matrices."""
from pathlib import Path
from argparse import ArgumentParser
import csv,json,math
import numpy as np
from records import read,root
from stack import cuts
def write(out,name,header,rows):
    def fmt(x):return f'{float(x):.10g}' if isinstance(x,(float,np.floating)) else x
    with (out/(name+'.csv')).open('w',encoding='utf8',newline='') as f:
        w=csv.writer(f,lineterminator='\n')
        w.writerow(header.split())
        for row in rows:w.writerow(list(map(fmt,row)))
def vector(r,terms):
    z=np.zeros(len(r.ports))
    for port,sign in terms.items():z[r.ports.index(port)]=sign
    return z
def value(r,terms):
    v=vector(r,terms)
    last=v@r.mesh_z@v
    return v@r.z@v,float(abs(1-last[-2]/last[-1]))
def observables(k,r):
    if k.startswith('stack_'):
        keys=cuts[k.split('_')[-1]][1]
        for name in keys:yield name,{name:1}
        if len(r.ports)>len(keys):
            a,b=r.ports[-2:]
            yield a+'/'+b,{a:1,b:-1}
    elif k.startswith('osc_'):
        yield 'Y1.2',{'Y1.2':1}
        yield 'C40.2',{'C40.2':1}
        yield 'Y1/C40',{'Y1.4':1,'Y1.2':-1,'C40.1':-1,'C40.2':1}
    else:
        for name in r.ports:yield name,{name:1}
def measurements(data):
    pairs=[('before_'+k,'after_'+k) for k in json.loads((root/'probes.json').read_bytes())]
    pairs.extend([('stack_before_'+k,'stack_after_'+k) for k in cuts])
    pairs.append(('osc_before_TCXO','osc_after_TCXO'))
    for old,new in pairs:
        a,b=data[old],data[new]
        assert a.ports==b.ports and np.array_equal(a.freq,b.freq)
        for port,terms in observables(old,a):
            oldz,err1=value(a,terms)
            newz,err2=value(b,terms)
            for f,za,zb in zip(a.freq,oldz,newz):
                yield old.replace('before_',''),port,int(f),za.real,za.imag,abs(za),zb.real,zb.imag,abs(zb),100*(1-abs(zb/za)),za.imag/(2*np.pi*f)*1000,zb.imag/(2*np.pi*f)*1000,100*err1,100*err2
def tables(out,data):
    out.mkdir(exist_ok=True,parents=True)
    header='model probe MHz R_before_ohm X_before_ohm abs_before_ohm R_after_ohm X_after_ohm abs_after_ohm reduction_pct L_before_nH L_after_nH check_before_pct check_after_pct'
    points=[];loops=[]
    for row in measurements(data):
        (loops if row[0].startswith(('stack_','osc_')) else points).append(row)
    assert len(points)==123*6 and len(loops)==10*5+3*6
    write(out,'returns',header,points)
    write(out,'loops',header,loops)
    rows=[]
    for k,r in sorted(data.items()):
        assert r.delta<r.job['target_deltaS']
        err=max(value(r,q)[1] for _,q in observables(k,r))
        rows.append([k,len(r.ports),r.passes,r.cells,r.job['target_deltaS'],r.delta,r.max_sv,r.asymmetry,r.min_re,100*r.last_change,100*err])
    write(out,'mesh','model ports passes mesh_cells target_deltaS final_deltaS max_sv max_asymmetry min_eig_ReZ max_open_dZ_pct max_reported_dZ_pct',rows)
    sens=[]
    for suf in ['','_fine','_narrow','_broad']:
        a,b=[data[k+'_DAC'+suf] for k in ('before','after')]
        for t in a.ports[:6]:
            for f in (200,1000,2000):
                u,v=[abs(r.point(t,f))for r in (a,b)]
                sens.append([suf[1:] or 'base',a.job['contact_width_mm'],t,f,u,v,100*(1-v/u)])
    write(out,'sensitivity','case width_mm pin MHz old_ohm new_ohm reduction_pct',sens)
    matches=[]
    for key in ('before_TERM','stage_TERM_040','stage_TERM_062','after_TERM'):
        d=data[key]
        for channel in (1,2):
            p,n=[f'R{channel}{pin}.2' for pin in ([1,0] if channel==1 else [0,1])]
            for f in d.freq:
                a,b=d.point(p,f),d.point(n,f)
                matches.append([key,channel,int(f),p,n,abs(a),abs(b),1000*abs(a-b)])
    write(out,'terminals','case channel MHz P_pin N_pin abs_P_ohm abs_N_ohm difference_mOhm',matches)
    peak=[v for v in points if v[2]==1000]
    print(len(rows),'CST cases,',len(peak),'probes at 1 GHz,',len(loops),'stack measurements')
    print('worst mesh change',max((v[-1],v[0]) for v in rows))
    print('1 GHz lower by >5%:',sum(v[9]>5 for v in peak),'; higher by >1%:',sum(v[9]<-1 for v in peak))
    print('largest local Z (ohm)',max((v[5],v[1]) for v in peak),max((v[8],v[1]) for v in peak))
if __name__=='__main__':
    parser=ArgumentParser()
    parser.add_argument('--out',type=Path,default=root.parents[1]/'docs'/'ground')
    args=parser.parse_args()
    tables(args.out,read())
