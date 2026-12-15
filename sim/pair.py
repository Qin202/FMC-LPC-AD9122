"""ADS MCLIN through pairs are 1-4 and 2-3. Differential ports are (1,2) and (4,3)."""
from ads_read import f, os, Path, subprocess, csv, math, re
import cmath
exe=Path(os.environ.get('HPEESOF_DIR',r'C:\Program Files\Keysight\ADS2027'))/'bin'/'dsdump.exe'
text=subprocess.check_output([exe,f.parent/'local/FMC_pair.ads.ds']).decode('utf8',errors='replace')
data=[]
def db(z):
    return 20*math.log10(max(abs(z),1e-15))
for block in re.finditer(r'(?m)^\d+: ([\d.eE+-]+)\r?\n((?:\([^\n]+\n){16})',text):
    freq=float(block[1])/1e6
    s=[complex(float(x),float(y)) for x,y in re.findall(r'\(([^,]+), ([^)]+)\)',block[2])]
    assert abs(s[12])>.65
    r=(s[0]-s[1]-s[4]+s[5])/2
    t=(s[12]-s[13]-s[8]+s[9])/2
    z=100*cmath.sqrt(((1+r)**2-t*t)/((1-r)**2-t*t))
    data.append([freq,db(r),db(t),z.real,z.imag])
assert len(data)==500
with (f/'pair.csv').open('w',newline='') as o:
    w=csv.writer(o)
    w.writerow(['MHz','Sdd11_dB','Sdd21_dB','Zdiff_real_ohm','Zdiff_imag_ohm'])
    w.writerows([round(v,6) for v in row] for row in data)
print(data[49],data[99],max(r[1] for r in data))
