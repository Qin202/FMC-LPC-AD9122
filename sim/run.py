from pathlib import Path
import subprocess,sys,os
exe=os.environ.get('LTSPICE',r'C:\Program Files\ADI\LTspice\LTspice.exe')
for f in sys.argv[1:]:
 p=Path(f).resolve()
 r=subprocess.run([exe,'-b',p.name],cwd=p.parent,timeout=80)
 log=p.with_suffix('.log').read_bytes()
 print(log.decode('utf-16' if b'\x00' in log[:4] else 'utf-8',errors='replace')[-720:])
