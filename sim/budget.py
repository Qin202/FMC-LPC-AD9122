from pathlib import Path
import csv,math,itertools,subprocess
from sweep import run,root,np
# 25 MHz OSCin, R=1, no doubler. The total feedback divisor includes P.
fref=25_000_000
feedback=3*40
assert fref*feedback==3_000_000_000
with (root/'pll_margin.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['kvco_MHz_V','cp_pad_pF','c43_nF','unity_kHz','PM_deg'])
 for cap,c43 in itertools.product([.3,.6,1.,2.],[120,150,180]):
  s=(root/'pll.cir').read_text().replace('0.6p',str(cap)+'p').replace('150n',str(c43)+'n')
  m=run(s);freq=m['frequency'].real
  for kv in [17,20,23]:
   T=m['v(vt)']*.0032*(kv*1e6)/(feedback*2j*np.pi*freq)
   i=np.where(abs(T)<1)[0][0]
   w.writerow([kv,cap,c43,round(freq[i]/1000,3),round(180+np.angle(T[i],deg=True),3)])
with (root/'power_budget.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['scenario','rail','Vin','Vout','A_budget','W_load_loss','Tj_est_C_at_55C'])
 for case,v5,v24 in [('nominal',.8*(1+43/8.2),2.4),('high',.8224*(1+43*1.01/(8.2*.99)),.8224*(1+2*1.01/.99))]:
  for tag,v,a,b,i in [('ANA',v5,47,15,.1),('PLL',v5,47,15,.35),('DIG',v24,15,12,.75),('CLK',v24,15,12,.15),('single_buck_DIG',v5,15,12,.75)]:
   o=.8*(1+a/b) if case=='nominal' else .792*(1+a*.99/b/1.01)-a*.0001
   pd=(v-o)*i
   w.writerow([case,tag,*[round(y,4) for y in (v,o,i,pd,55+62.5*pd)]])
