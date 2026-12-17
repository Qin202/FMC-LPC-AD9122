"""25 MHz 8122S input loading sensitivity. No IC macro-model or jitter prediction."""
import csv, os, subprocess, sys
from pathlib import Path
import numpy as np

BASE = next(d for d in Path(__file__).resolve().parents if (d/'sim/AD9122_LPF_TCXO.cir').is_file())
sys.path.insert(0,str(BASE/'sim'))
from sweep import exe, read

WORK=BASE/'local/low_cost_tcxo/screen'
# Model placeholders, not characterized oscillator source impedances.
RS=(50,250,1000)
# series resistance at R40, R41, receiver bias and input capacitance
MODES={
    'LMK_as_routed': (330,510,'100k',1.5),
    'LMK_no_div': ('1m','1T','100k',1.5),
    'AD9516_diff': ('1m','1T',4800,2),
    'AD9516_diff_Rmin': ('1m','1T',4000,2),
}
F=25e6
NH=79
NS=8192

def deck():
    # Use the same short launch to compare receivers. AD9516 has not been routed.
    lines=(BASE/'sim/AD9122_LPF_TCXO.cir').read_text().splitlines()
    parts=[l.split() for l in lines if l.startswith(('C','L','T','R'))]
    assert {p[0] for p in parts}==set(
        'Rdriver Cpad LY1 T0 R40 T1 T2 R41 LR41 C41 C42 LC42 T3 T4 Cbp Cend Cother Rbiasp Rbiasn'.split()
    ), 'Check that the TCXO model still matches this comparison.'
    nets=['* 25MHz reference: AC channel gains, drive AC 1','Vsrc src 0 AC 1']
    vlist=[]
    for i,rs in enumerate(RS):
        nets += [f'Rref{i} src ref{i} {rs}',f'Rload{i} ref{i} 0 10k',f'Cload{i} ref{i} 0 10p']
        vlist.append(f'V(ref{i})')
        for label,(r40,r41,rin,cin) in MODES.items():
            pre=f'{label}{i}_'
            nets.append(f'E{pre}driver {pre}drv {pre}gy src 0 1')
            vals={'Rdriver':rs,'R40':r40,'R41':r41,'Rbiasp':rin,'Cend':f'{cin}p',
                  'Cother':f'{cin}p','Rbiasn':5300 if label.startswith('AD') else rin}
            for name,*tail in parts:
                row=[name+pre]+tail
                for j in range(1,5 if name.startswith('T') else 3):
                    if row[j]=='0':continue
                    row[j]=pre+row[j]
                if name in vals:row[3]=str(vals[name])
                nets.append(' '.join(row))
            vlist+=['V('+pre+n+')' for n in ('osc_p','osc_n')]
    nets+=['.save '+' '.join(vlist),f'.ac lin {NH} 25Meg {25*NH}Meg','.end']
    return '\n'.join(nets)+'\n'

def slew(v):
    amp=np.ptp(v)
    v=np.roll(v,len(v)//4-v.argmin())
    a=v[len(v)//4:3*len(v)//4+1]
    def crossing(threshold):
        level=v.min()+amp*threshold
        j,=np.flatnonzero((a[:-1]<level)&(a[1:]>=level))
        return j+(level-a[j])/(a[j+1]-a[j])
    steps=[crossing(.2),crossing(.8)]
    return .6*amp*NS*F*1e-9/(steps[1]-steps[0])

def simulate():
    WORK.mkdir(exist_ok=True,parents=True)
    file=WORK/'tcxo_8122s.cir'
    file.write_text(deck(),encoding='ascii')
    subprocess.run([exe,'-b',file.name],cwd=WORK,timeout=60,check=True)
    raw=file.with_suffix('.raw')
    assert raw.stat().st_mtime>=file.stat().st_mtime
    x=read(raw)
    freq=np.arange(1,NH+1)*F
    assert np.allclose(x['frequency'].real,freq)
    phase=np.arange(NS)*2*np.pi/NS
    def wave(xf):
        return np.fft.irfft(np.r_[0,xf],n=NS)
    assert np.isclose(slew(.4*np.sin(phase)),.6*.8*np.pi*F*1e-9/np.arcsin(.6),rtol=1e-5)
    result=[]
    for i,rs in enumerate(RS):
        rated=x[f'v(ref{i})']
        assert np.allclose(rated,1/(1+rs*(.0001+2j*np.pi*freq*10e-12)),rtol=1e-5)
        for k in [0,1.8,3,5]:
            a=np.sin(phase)
            # Match Vpp at 10 kohm || 10 pF, then keep the generator unchanged.
            xf=np.fft.rfft(np.tanh(k*a) if k else a)[1:NH+1]
            xf*=.8/np.ptp(wave(xf*rated))
            assert abs(np.ptp(wave(xf*rated))-.8)<1e-7
            for label in MODES:
                pre=label.lower()+str(i)+'_'
                r=wave(xf*(x['v('+pre+'osc_p)']-x['v('+pre+'osc_n)']))
                assert abs(slew(r)-slew(-r))<1e-5
                result.append([label,rs,k,round(float(np.ptp(r)),6),round(float(slew(r)),6)])
    return result

if __name__=='__main__':
    rows=simulate()
    with (WORK/'tcxo_8122s.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.writer(f)
        w.writerow(['input','assumed_Rs_ohm','clip_k','ac_Vpp','slew20_80_V_ns'])
        w.writerows(rows)
    assert len(rows)==48
    for label in MODES:
        a=np.array([r[-2:] for r in rows if r[0]==label])
        print(label, 'Vpp and V/ns min',a.min(0),'max',a.max(0))
    print(WORK/'tcxo_8122s.csv')
