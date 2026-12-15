from pathlib import Path
import csv,math,re,subprocess,os
f=Path(__file__).resolve().parent
def data(ds):
 path=Path(os.environ.get('HPEESOF_DIR',r'C:\Program Files\Keysight\ADS2027'))/'bin'/'dsdump.exe'
 s=subprocess.check_output([path,ds]).decode('utf8',errors='replace')
 for v in re.finditer(r'(?m)^\d+: ([\d.eE+-]+)\r?\n((?:\([^\n]+\n){4})',s):
  yield [float(v[1])/1e6]+[20*math.log10(max(1e-20,math.hypot(float(x),float(y)))) for x,y in re.findall(r'\(([^,]+), ([^)]+)\)',v[2])]
if __name__=='__main__':
 d=list(data(f.parent/'local/LPF100.ads.ds'));assert len(d)==1200
 print(d[0],d[199],d[799],max(r[1] for r in d[:200]),max(r[4] for r in d[:200]))
 with open(f/'ADS_100.csv','w',newline='') as o:
  w=csv.writer(o);w.writerow(['MHz','S11_dB','S12_dB','S21_dB','S22_dB']);w.writerows([round(x,6) for x in r] for r in d)
