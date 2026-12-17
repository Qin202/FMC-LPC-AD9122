"""Launch isolated CST sessions and save complex S matrices. Use the CST 2026 bundled Python."""
from pathlib import Path
import cst.interface as ci
import cst.results as res
import sys,json,time,traceback,re

def readout(dst):
    r = res.ProjectFile(str(dst.resolve())).get_3d()
    out,info={},{}
    for t in r.get_tree_items():
        match=re.fullmatch(r'1D Results\\S-Parameters\\S\d+,\d+',t)
        if not match and not ('ZRef ' in t or 'Adaptive Meshing' in t):continue
        try:
            k=r.get_result_item(t)
            val=[[float(f),v.real,v.imag] for f,v in zip(k.get_xdata(),k.get_ydata())]
            if match:out[t.split('\\')[-1]]=val
            elif val:info[t]=val
        except Exception as ex:print('reading',t,str(ex)[:120])
    print(dst.stem,len(out),'S records',flush=True)
    if not out:raise ValueError("No S parameters found")
    ref=[row for t,vv in info.items() if 'ZRef ' in t for row in vv]
    meta = dst.with_suffix('.json')
    z0 = json.loads(meta.read_text(encoding='utf-8-sig')).get('Z0',5) if meta.is_file() else 5
    assert ref and all(abs(v-z0)<1e-6 and abs(j)<1e-6 for f,v,j in ref)
    dst.with_suffix('.mesh.json').write_text(json.dumps(info),encoding='utf8')
    dst.with_suffix('.s.json').write_text(json.dumps(out),encoding='utf8')
def solve(de,path):
    job=json.loads(path.read_text(encoding='utf-8-sig'))
    dst=path.with_suffix('.cst')
    if dst.exists():raise FileExistsError(dst.name)
    p=de.new_mws()
    print(dst.stem,'start',time.ctime(),flush=True)
    try:
        m=p.model3d
        for title,block in job['history']:
            try:m.add_to_history(title,block)
            except Exception as exc:
                print("Stage",title,str(exc)[:250],flush=True)
                raise
        print(m.get_active_solver_name(),flush=True)
        p.save(str(dst.resolve()))
        m.run_solver()
        p.save()
        path.with_suffix('.tree').write_text('\n'.join(m.get_tree_items()),encoding='utf8')
        print('complete',time.ctime(),flush=True)
    finally:
        msg=str(p.get_messages())
        path.with_suffix('.messages').write_text(msg,encoding='utf8')
        print(msg[-500:],flush=True)
        p.close()
    readout(dst)
if __name__=='__main__':
    if sys.argv[1]=='--read':
        for s in sys.argv[2:]:readout(Path(s))
    else:
        de=ci.DesignEnvironment.new()
        de.set_quiet_mode(True)
        print('CST',de.pid(),time.ctime(),flush=True)
        try:
            for arg in sys.argv[1:]:
                solve(de,Path(arg))
        finally:de.close()
