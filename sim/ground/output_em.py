"""AC multiport comparison of the routed DAC-to-SMA paths with and without local CST artwork."""
from pathlib import Path
import numpy as np
from spice import design, sim
from records import read
from metrics import write
from sweep import run

out = sim.parent/'docs'
repo = Path(__file__).resolve().parent/'outputs'
PORTS = {
    1: 'U1.67 U1.66 R11.1 R10.1 C120.1 C120.2 L5.1 L4.1 R16.2 J2.5',
    2: 'U1.59 U1.58 R21.1 R20.1 C123.1 C123.2 L9.1 L8.1 R26.2 J3.5',
}
SWEEP = '.ac lin 1001 1Meg 1001Meg'


def split(ch, text):
    """Remove only the two interconnects, retaining the LMH6702 and all its feedback."""
    names = PORTS[ch].split()
    data = {p[0]: p for p in map(str.split, text.splitlines()) if p}
    r1, r2, c, la, lb, ro = (names[i].split('.')[0] for i in (2, 3, 4, 6, 7, 8))
    sequence = ['p', 'n', data[r1][1], data[r2][1], *data[c][1:3],
                data[la][1], data[lb][1], data[ro][2], 'load']
    lines = [(p[1], p[3], float(p[6][3:-1])*1e-12) for k,p in data.items() if k.startswith('T')]
    def leg(start):
        seen = {start}
        while True:
            before = len(seen)
            for a, b, _ in lines:
                if a in seen or b in seen:
                    seen.update((a, b))
            if len(seen) == before:
                return seen
    poles = [leg(k) for k in ('p', 'n', 'load')]
    assert all(set(sequence[j:8:2]) <= poles[j] for j in (0, 1))
    assert set(sequence[8:]) <= poles[2]
    exclude = set.union(*poles)
    assert len(exclude) == sum(map(len, poles))
    cuts = {r1,r2,'L'+r1,'L'+r2,c,'Ip','In','Cp','Cn','Rload','.ac','.end'}
    pads = {}
    core = []
    for line in text.splitlines():
        p = line.split()
        if not p or p[0] in cuts:
            continue
        if p[0].startswith('T') and p[1] in exclude:
            assert p[5]=='Z0=50' and p[6].endswith('p')
            continue
        if p[0].startswith('Cpad') and p[1] in exclude:
            pads[p[1]] = float(p[3][:-1])*1e-12
            continue
        core.append(line)
    assert set(pads) == set(sequence)
    assert data[c][3]=='2.2p' and data[r1][3]==data[r2][3]=='49.9'
    assert data['Cp'][3]==data['Cn'][3]=='3p' and data['Rload'][3]=='50'
    terms = []
    for name in (r1, r2):
        p = data['L'+name]
        terms.append((49.9+float(p[4].split('=')[1]), float(p[3])))
    return core, sequence, terms, [e for e in lines if e[0] in exclude], pads


def middle(core, nodes, terms, freq):
    """LTspice three-port admittance from repeated current injection at the original DC bias."""
    z = np.zeros((len(freq),3,3), complex)
    loads = np.array([terms[0][0],terms[1][0],50.])
    for src in range(3):
        parts = core.copy()
        for i, n in enumerate(nodes[6:9]):
            parts += [f'Rtest{i} {n} 0 {loads[i]:.12g}',
                      f'Itest{i} 0 {n} DC {0.0117 if i<2 else 0} AC {int(i==src)}']
        result = run('\n'.join(parts+[SWEEP,'.end','']))
        idx = freq.astype(int)-1
        np.testing.assert_allclose(result['frequency'].real[idx], freq*1e6)
        for i, n in enumerate(nodes[6:9]):
            z[:,i,src] = result[f'v({n})'][idx]
    return np.linalg.inv(z) - np.diag(1/loads)


def analytic(nodes, lines, pads, freq):
    """Exact lossless 50 ohm lines and pad capacitors. Internal junctions eliminated by Kron reduction."""
    extra = sorted({n for a,b,t in lines for n in (a,b)}-set(nodes))
    idx = {n:i for i,n in enumerate(nodes+extra)}
    y = np.zeros((len(freq),len(idx),len(idx)), complex)
    for a,b,td in lines:
        i,j = idx[a],idx[b]
        phi = 2*np.pi*freq*1e6*td
        y[:,i,i] += -1j/(50*np.tan(phi))
        y[:,j,j] += -1j/(50*np.tan(phi))
        y[:,i,j] += 1j/(50*np.sin(phi))
        y[:,j,i] += 1j/(50*np.sin(phi))
    for n,c in pads.items():
        y[:,idx[n],idx[n]] += 2j*np.pi*freq*1e6*c
    return y[:,:10,:10] - y[:,:10,10:] @ np.linalg.solve(y[:,10:,10:],y[:,10:,:10])


def loaded(y, active, terms, freq):
    y = y.copy()
    jw = 2j*np.pi*freq*1e6
    for k in (0,1):
        y[:,k,k] += jw*3e-12
        r, l = terms[k]
        y[:,2+k,2+k] += 1/(r+jw*l)
    y[:,4:6,4:6] += (jw*2.2e-12)[:,None,None]*np.array([[1,-1],[-1,1]])
    y[:,6:9,6:9] += active
    y[:,9,9] += 1/50
    i = np.zeros((len(freq),10,1), complex)
    i[:,0,0],i[:,1,0] = .0117,-.0117
    return np.linalg.solve(y,i)[:,9,0]


def verify(ch, returns, freq):
    text = design(ch, 'after', returns, 200)
    core,nodes,terms,lines,pads = split(ch, text)
    active = middle(core,nodes,terms,freq)
    original = analytic(nodes,lines,pads,freq)
    ac = loaded(original,active,terms,freq)
    r = run(text.replace('.ac lin 12001 1 1.2G', SWEEP))
    direct = r['v(load)'][freq.astype(int)-1]
    err = max(abs(ac/direct-1))
    print('CH', ch, 'max complex relative error',err,flush=True)
    assert err < 2e-5
    return original, active, terms, ac, err


def combine(models, returns, directory=out, suffix='', cache=None):
    rows, responses = [], {}
    mesh = []
    for ch in [1, 2]:
        src = models[f'io{ch}'+suffix]
        dst = models[f'sma{ch}'+suffix]
        freq = src.freq
        assert np.array_equal(dst.freq, freq) and sorted(freq) == list(freq)
        assert src.ports + dst.ports == PORTS[ch].split()
        if cache is None:
            cache = {}
        key = (ch,tuple(freq))
        if key not in cache:
            cache[key] = verify(ch, returns, freq)
        original, active, terms, _, err = cache[key]
        for name, job in [('io',src), ('sma',dst)]:
            assert job.delta < job.job['target_deltaS']
            mesh.append([name+str(ch),len(job.ports),int(job.passes),int(job.cells),
                         job.delta,job.max_sv,job.asymmetry,err])
        b = np.linalg.inv(src.z)
        c = np.linalg.inv(dst.z)
        for name in ('lines', 'dac_em', 'sma_em', 'both_em'):
            y = original.copy()
            if name in ('dac_em','both_em'):
                y[:,:8,:8] = b
            if name in ('sma_em','both_em'):
                y[:,8:,8:] = c
            v = loaded(y,active,terms,freq)
            responses[ch,name] = v
        responses[ch,'sma_only'] = dst.s[:,1,0]
    # Slopes at 200 MHz use 180 and 220 MHz. The last 1 GHz adaptive point is not used here.
    assert np.array_equal(freq,[20,50,80,100,120,150,180,200,220,1000])
    for name in ('lines', 'dac_em', 'sma_em', 'both_em', 'sma_only'):
        a, b = (responses[ch,name][:-1] for ch in (1,2))
        f = freq[:-1]
        phase = np.unwrap(np.angle(b/a))
        gd = -np.gradient(phase, 2*np.pi*f*1e6, edge_order=2)*1e12
        for i in range(len(f)-1):
            rows.append([name,int(f[i]),gd[i],np.degrees(phase[i]),20*np.log10(abs(b[i]/a[i])),
                         a[i].real,a[i].imag,b[i].real,b[i].imag])
        print(name,'skew_ps',np.round(gd[:-1],4),'phase_deg@200',round(np.degrees(phase[-2]),5))
    write(directory, 'channel_em'+suffix, 'case MHz CH2_minus_CH1_ps phase_deg gain_dB '
          'CH1_real CH1_imag CH2_real CH2_imag',rows)
    write(directory, 'channel_mesh'+suffix, 'case ports passes cells max_delta_s max_sv max_nonreciprocity '
          'line_model_complex_relative_error',mesh)
    return responses


if __name__ == '__main__':
    models, returns, cache = read(repo), read(), {}
    for suffix in ('', '_fine'):
        print(suffix or 'base')
        combine(models, returns, suffix=suffix, cache=cache)
