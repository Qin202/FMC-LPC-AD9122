"""Load CST port data. S is power-wave normalized to equal, real Z0."""
from pathlib import Path
import json, math, sys
import numpy as np
def matrix(port_data,ports,z0=5.0):
    n=len(ports)
    freqs=np.array([row[0] for row in port_data['S1,1']])
    assert len(freqs)>0 and len(port_data)==n*n
    s=np.empty((len(freqs),n,n),complex)
    for i in range(n):
        for j in range(n):
            data=np.array(port_data[f'S{i+1},{j+1}'])
            assert np.array_equal(data[:,0],freqs)
            s[:,i,j]=data[:,1]+1j*data[:,2]
    eye=np.eye(n)
    z=z0*np.linalg.solve(eye-s,eye+s)
    return freqs,s,z

class Result:
    def __init__(self,path=None,record=None):
        def load(suffix):
            if record is not None:return record[{'.json':'job','.s.json':'s','.mesh.json':'mesh'}[suffix]]
            return json.loads(Path(str(path)+suffix).read_text(encoding='utf8'))
        self.job=job=load('.json')
        self.ports=list(job['ports'])
        self.freq,self.s,self.z=matrix(load('.s.json'),self.ports,job['Z0'])
        assert set(self.freq)==set(job['frequencies_MHz'])
        self.max_sv=float(np.linalg.svd(self.s,compute_uv=False).max())
        self.asymmetry=float(abs(self.s-self.s.transpose(0,2,1)).max())
        self.min_re=float(np.linalg.eigvalsh(self.z.real).min())
        meta=load('.mesh.json')
        zref=[row for k,v in meta.items() if 'ZRef ' in k for row in v]
        assert zref and all(abs(r-job['Z0'])<1e-6 and abs(x)<1e-6 for f,r,x in zref)
        self.passes,self.cells,_=next(v[-1] for k,v in meta.items() if k.endswith('Meshcells'))
        self.delta=next(v[-1][1] for k,v in meta.items() if k.endswith('All S-Parameters'))
        assert self.max_sv < 1.0001 and self.asymmetry < 1e-5 and self.min_re>-1e-4
        sm={k.split('\\')[-1]:v for k,v in meta.items() if '\\S-Parameters\\S' in k}
        self.iterations,self.mesh_s,self.mesh_z=matrix(sm,self.ports,job['Z0'])
        zm=self.mesh_z
        assert zm.shape[0]==self.passes and len(zm)>=2
        self.last_change=float(abs(np.diagonal(zm[-1]-zm[-2])/np.diagonal(zm[-1])).max())
    def relative_change(self,a,b=None):
        idx=self.ports.index(a)
        v=np.zeros(len(self.ports))
        v[idx]=1
        if b is not None:v[self.ports.index(b)]=-1
        first,last=v@self.mesh_z[-2:]@v
        return float(abs(1-first/last))
    def row(self,p,f):
        return self.z[list(self.freq).index(f),self.ports.index(p)]
    def point(self,p,f):
        return self.row(p,f)[self.ports.index(p)]
    def loop(self,a,b,f):
        # Algebraic loop for equal and opposite currents at the two local ports.
        i,j=self.ports.index(a),self.ports.index(b)
        m=self.z[list(self.freq).index(f)]
        return m[i,i]+m[j,j]-m[i,j]-m[j,i]
    def show(self):
        print('passes %d cells %d deltaS %.5g worst_last_dZ %.2f%% SV %.7f'%(self.passes,self.cells,self.delta,self.last_change*100,self.max_sv))
        for p in self.ports:
            print(p,' '.join('%.4f'%abs(self.point(p,f)) for f in self.freq),'%.3f nH'%(self.point(p,1000).imag/2/np.pi) if 1000 in self.freq else '')
if __name__=='__main__':
    for path in sys.argv[1:]:
        print(path)
        Result(path).show()
