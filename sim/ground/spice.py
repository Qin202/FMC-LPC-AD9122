"""Small-signal routed re-check and TCXO edge screen with extracted return impedance."""
from pathlib import Path
import re,csv,subprocess,sys
import numpy as np
from records import read,root
from metrics import write
sim=root.parent
sys.path.insert(0,str(sim))
from sweep import case,exe
from trace_geometry import read_traces, trace_length
out=sim.parent/'docs'/'ground'
temp=sim.parent/'local'/'ground'/'spice'
def fit(r,port,mhz):
    z=r.point(port,mhz)
    return float(z.real),float(z.imag/(2*np.pi*mhz*1e6))
def design(ch,stage,data,mhz,peak_ma=11.7,*,source=None):
    s=(sim/f'CH{ch}_routed.cir').read_text() if source is None else source
    extra=[]
    if stage!='ideal':
        for j in [0,1,5,7,8]:
            ref=f'R{10*ch+j}'
            z=data[stage+('_TERM' if j<2 else f'_AMP{ch}')]
            loss,L=fit(z,ref+'.2',mhz)
            s,n=re.subn(r'^('+ref+r' \S+ )0 ',r'\1g'+ref+' ',s,flags=re.M)
            assert n==1
            extra.append(f'L{ref} g{ref} 0 {L:.10g} Rser={loss:.10g}')
    s=s.replace('AC 11.7m',f'AC {peak_ma:.8f}m')
    return s.replace('.ac lin','\n'.join(extra)+'\n.ac lin')
def channels(d):
    rows=[]
    for ch in (1,2):
        for stage,hz in [('ideal',200),('before',200),('after',200),('before',1000),('after',1000)]:
            v=case(design(ch,stage,d,hz))
            # Keep the dc bias current, scale only the differential stimulus.
            peak=11.7/v[0]
            scaled=design(ch,stage,d,hz,peak)
            y=case(scaled)
            rows.append([ch,stage,hz,*v,peak,y[0],y[1]])
            print(ch,stage,hz,'dB200',round(float(20*np.log10(v[1]/v[0])),5),'delay_ps',round(float(v[6]*1000),3),'image',round(float(v[8]),4),flush=True)
            if stage=='after' and hz==200 and ch==1:
                (sim/'AD9122_LPF_EM.cir').write_text(scaled)
    header='channel return_model ref_MHz LF_Vpp at200_Vpp pb_min_dB pb_max_dB gd_min_ns gd_max_ns ripple_ns residual_deg worst_image_dB ZdiffLF_ohm Zdiff200_ohm CM_ratio_pct calibrated_peak_mA scaled_LF_Vpp scaled_200_Vpp'
    write(out,'output_check',header,rows)
def lengths():
    tracks=read_traces(sim.parent/'docs')
    distance=trace_length
    def segments(n):return [r for r in tracks if r['net']==n]
    def total(n):return sum(map(distance,segments(n)))
    parts=segments('XOD')
    assert len(parts)==2
    main,=[distance(r)for r in parts if abs(float(r['x2'])-float(r['x1']))<.001]
    return np.array([total('XO'),total('XOD')-main,main,total('OSC_P'),total('OSC_N')])*5.95
def oscillator(d,rail,swing,tr,driver,cinput,tol):
    # Single-ended excitation centred around the AC common mode. The initial
    # ramp suppresses artificial capacitor offset at the operating point.
    t0,t1,t2,t3,t4=lengths()
    y,l1=fit(d['h25_TCXO_fine'],'Y1.2',200)
    r,l2=fit(d['after_CLKS'],'R41.2',200)
    u,l3=fit(d['after_REF'],'C42.2',200)
    v=rail*swing/2
    t=tr/.8
    return f"""* 25 MHz 8122H to LMK04828 OSCin, incremental voltages
Vinit init 0 PWL(0 0 .1n 1)
Vclk clk 0 PULSE({-v} {v} 2n {t}n {t}n {20-t}n 40n)
Bdrv drv gy V=V(init)*V(clk)
Rdriver drv xo {driver}
Cpad xo 0 0.60p
LY1 gy 0 {l1} Rser={y}
T0 xo 0 a 0 Z0=50 TD={t0}p
R40 a b {470*(1+tol)}
T1 b 0 c 0 Z0=50 TD={t1}p
T2 b 0 e 0 Z0=50 TD={t2}p
R41 c gr {1000*(1-tol)}
LR41 gr 0 {l2} Rser={r}
C41 e acp 10n Rser=0.08 Lser=0.45n
C42 acn gn 10n Rser=0.08 Lser=0.45n
LC42 gn 0 {l3} Rser={u}
T3 acp 0 osc_p 0 Z0=50 TD={t3}p
T4 acn 0 osc_n 0 Z0=50 TD={t4}p
Cbp b 0 0.32p
Cend osc_p 0 {cinput}p
Cother osc_n 0 {cinput}p
Rbiasp osc_p 0 100k
Rbiasn osc_n 0 100k
.options plotwinsize=0
.save V(xo) V(osc_p) V(osc_n)
.tran 0 205n 0 15p
.end
"""
def waveform(deck):
    temp.mkdir(parents=True,exist_ok=True)
    file=temp/'AD9122_LPF_TCXO.cir'
    file.write_text(deck)
    subprocess.run([exe,'-b',file.name],cwd=temp,timeout=60,check=True)
    raw=file.with_suffix('.raw')
    assert raw.stat().st_mtime>=file.stat().st_mtime
    s=raw.read_bytes()
    h,a=s.split('Binary:\n'.encode('utf-16le'));h=h.decode('utf-16le')
    names=[x.split()[1].lower() for x in h.split('Variables:\n')[-1].splitlines() if x.strip()]
    dt=np.dtype([(n,'<f8' if n=='time' or 'double' in h.split('Flags:')[-1].splitlines()[0].lower() else '<f4')for n in names])
    v=np.frombuffer(a,dtype=dt)
    time=abs(v['time'])*1e9
    assert time[0]<1e-4 and time[-1]>204.9, 'Expected full transient starting at zero'
    s=v['v(osc_p)'].astype(float)-v['v(osc_n)']
    i=(time>=155)&(time<195)
    lo,hi=s[i].min(),s[i].max()
    def edge(a,b,rise):
        ix=(time>=a)&(time<=b)
        x=time[ix]
        y=(s[ix]-lo)/(hi-lo)
        if not rise:y=1-y
        def cross(level):
            j=np.where((y[:-1]<level)&(y[1:]>=level))[0][0]
            return x[j]+(x[j+1]-x[j])*(level-y[j])/(y[j+1]-y[j])
        return (hi-lo)*.60/(cross(.8)-cross(.2))
    return hi-lo,edge(155,178,True),edge(178,201,False)
def clock(d):
    d={**d,**read(root/'clock25')}
    rows=[]
    # Both parts share PLL_3V3. Sweep the TI operating range (3.15 to
    # 3.45 V). 80% swing combined with 8 ns is an extra stress assumption.
    for label,rail,swing,tr,ro,cin,tol in [
        ('slow',3.15,.8,8,60,2.5,.01),('hot_low',3.15,.8,8,30,1.5,.01),
        ('fast',3.45,1.,.8,12,1.,-.01),('loaded',3.45,1.,8,60,2.5,-.01),
        ('mid',3.3,.94,2.5,30,1.5,0)]:
        s=oscillator(d,rail,swing,tr,ro,cin,tol)
        v=waveform(s)
        if label=='mid':
            (sim/'AD9122_LPF_TCXO.cir').write_text(s)
        print(label,*(round(float(x),5) for x in v),flush=True)
        rows.append([label,rail,swing,tr,ro,cin,tol,*v])
    write(out,'osc_input','corner VDD_V swing_fraction tr10_90_ns source_ohm load_pF divider_error Vpp rise20_80_V_ns fall20_80_V_ns',rows)
    # Same launch and oscillator model, isolate the effect of the resistor swap.
    # Include the former +/-10% stress range separately from the operating range.
    extra=[]
    for label,rail,swing,tr,ro,cin,tol in [
        ('low',3.15,.8,8,60,2.5,.01),('high',3.45,1.,.8,12,1.,-.01),
        ('outside_low',2.97,.8,8,60,2.5,.01),('outside_high',3.63,1.,.8,12,1.,-.01)]:
        src=oscillator(d,rail,swing,tr,ro,cin,tol)
        for a,b in [(330,510),(470,1000)]:
            net=src.replace(f'R40 a b {470*(1+tol)}',f'R40 a b {a*(1+tol)}')
            net=net.replace(f'R41 c gr {1000*(1-tol)}',f'R41 c gr {b*(1-tol)}')
            extra.append([label,rail,swing,tr,ro,cin,tol,a,b,*waveform(net)])
    write(out,'divider25','corner VDD_V swing_fraction tr10_90_ns source_ohm load_pF divider_error R40_ohm R41_ohm Vpp rise20_80_V_ns fall20_80_V_ns',extra)
if __name__=='__main__':
    d=read()
    if 'xo' in sys.argv or len(sys.argv)==1:clock(d)
    if 'filter' in sys.argv or len(sys.argv)==1:channels(d)
