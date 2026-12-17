"""Generate LTspice line models from EasyEDA trace and pad exports. No field extraction."""
from sweep import root,case,np
from ground.trace_geometry import read_traces, trace_length
import csv,math
def rows(s):
 with open(root.parent/'docs'/s,encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def deck(ch,padscale):
 nodes={};lines=[];term={}
 def node(net,x,y):
  xy=float(x),float(y)
  for (n,a,b),v in nodes.items():
   if n==net and math.dist((a,b),xy)<.01:return v
  v='t'+str(len(nodes));nodes[net,*xy]=v;return v
 def relevant(n):return n.startswith(tuple(t+str(ch)+'_' for t in ('IOUT','LPF','MID','CH')))
 tracks=read_traces(root.parent/'docs')
 for t in tracks:
  if relevant(t['net']):
   for k in '12':node(t['net'],t['x'+k],t['y'+k])
 graph={v:set() for v in nodes.values()}
 for t in tracks:
  n=t['net']
  if not relevant(n):continue
  a,b=[node(n,t['x'+i],t['y'+i]) for i in '12']
  length=trace_length(t)
  z={.16:52,.17:50,.21:44}.get(round(float(t['width_mm']),2),50)
  # The editor may merge collinear traces across a tee. Split at projected junctions.
  xx,yy=float(t['x1']),float(t['y1'])
  dx,dy=float(t['x2'])-xx,float(t['y2'])-yy
  order=[(0,a),(length,b)]
  for (net,u,v),label in nodes.items():
   u-=xx;v-=yy
   at=(u*dx+v*dy)/length
   # The curved IOUT paths have explicit ends at the load and capacitor pads.
   # Project intermediate tee nodes onto straight tracks only.
   if 'angle_deg' not in t and n==net and .01<at<length-.01 and abs(dx*v-dy*u)<.005*length:
    order.append((at,label))
  order.sort()
  for (x,a),(y,b) in zip(order,order[1:]):
   graph[a].add(b);graph[b].add(a)
   lines.append(f'T{len(lines)} {a} 0 {b} 0 Z0={z} TD={5.95*(y-x):.4f}p')
 for r in rows('channel_pads.csv'):
  if not relevant(r['net']):continue
  n=node(r['net'],r['x'],r['y']);term[r['ref']+'.'+r['pin']]=n
  cp=.3652*float(r['area_mm2'])*padscale
  lines.append(f'Cpad{len(lines)} {n} 0 {cp:.5f}p')
 for net in set(k[0] for k in nodes):
  expected={v for k,v in nodes.items() if k[0]==net}
  seen=set();todo=[next(iter(expected))]
  while todo:
   label=todo.pop();seen.add(label);todo.extend(graph[label]-seen)
  assert seen==expected,(net,expected-seen)
 k=(ch-1)*3+120;l=(ch-1)*4+4
 def pins(ref):return ' '.join(term.get(ref+'.'+i,'0') for i in '12')
 for j,val in enumerate(['49.9','49.9','120','120','240','240','49.9','160','62','750']):
  r='R'+str(10*ch+j);pp=pins(r)
  if j==9:pp=pp.split()[0]+' bias'
  lines.append(r+' '+pp+' '+val)
 for j,val in enumerate(['2.2p','4.7p','8.2p']):
  r='C'+str(k+j);lines.append(r+' '+pins(r)+' '+val)
 for j in range(4):
  r='L'+str(l+j);lines.append(r+' '+pins(r)+' 27n Rser=.18 Cpar=.12p')
 u='U'+str(1+ch)+'.'
 lines.append('XU '+term[u+'3']+' '+term[u+'4']+' vp vn '+term[u+'1']+' LMH6702')
 p,n=[term['U1.'+i] for i in (['67','66'] if ch==1 else ['59','58'])]
 out=term['J'+str(ch+1)+'.5']
 lines.append(f'Ip 0 {p} DC 11.7m AC 11.7m\nIn 0 {n} DC 11.7m AC 11.7m 180\nCp {p} 0 3p\nCn {n} 0 3p\nRload {out} 0 50')
 import re
 text='* Channel %s with routed L1 lines and estimated pad C\n.include ../ref/LMH6702.lib\nVDD vp 0 4.44\nVSS vn 0 -4.514\nVbias bias 0 3.306667\n'%ch+'\n'.join(lines)+'\n.ac lin 12001 1 1.2G\n.end\n'
 for a,b in [(p,'p'),(n,'n'),(out,'load')]:text=re.sub(r'\b'+a+r'\b',b,text)
 return text
with open(root/'routed.csv','w',newline='') as f:
 w=csv.writer(f);w.writerow(['CH','pad_scale',*next(csv.reader(open(root/'corners.csv')))[1:]])
 for ch in [1,2]:
  for scale in [.65,1.,1.35]:
   s=deck(ch,scale)
   if scale==1:(root/f'CH{ch}_routed.cir').write_text(s)
   v=np.round(case(s),6);w.writerow([ch,scale,*v]);print(ch,scale,v)
