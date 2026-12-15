"""Preserve numeric output and simulation inputs without proprietary project files.

Use --mapping with a JSON object {public_case:[solver_stem,geometry_path]}.
Path names in the local mapping are never stored in the result archive.
"""
from pathlib import Path
from argparse import ArgumentParser
from hashlib import sha256
import gzip,json,re
from matrix import Result

root=Path(__file__).resolve().parent
def normalized(data):
    return data.replace(b'\r\n',b'\n')
def digest(data):
    return sha256(normalized(data)).hexdigest()
def collect(mapping,destination):
    destination.mkdir(parents=True,exist_ok=True)
    folder=destination/'geometry'
    folder.mkdir(exist_ok=True)
    rows={}
    for name,(stem,path) in sorted(mapping.items()):
        assert re.fullmatch('[a-zA-Z0-9_]+',name)
        def load(ext):return json.loads(Path(str(stem)+ext).read_bytes())
        job=load('.json')
        job.pop('history')
        geo=Path(path).read_bytes()
        assert sha256(geo).hexdigest()==job['geometry_sha256'],name
        ext='.stack.json' if 'bodies' in json.loads(geo) else '.geo.json'
        base=re.sub('_(fine|narrow|broad)$','',name)
        dest=folder/(base+ext)
        if dest.exists():assert digest(dest.read_bytes())==digest(geo),dest
        else:dest.write_bytes(normalized(geo))
        rows[name]=dict(geometry=dest.name,sha256_lf=digest(geo),job=job,s=load('.s.json'),mesh=load('.mesh.json'))
        x=Result(record=rows[name])
        assert x.delta<job['target_deltaS'],(name,x.delta)
    raw=json.dumps(rows,separators=(',',':'),allow_nan=False).encode()
    assert b':\\\\' not in raw and b'Users' not in raw and b'@' not in raw
    (destination/'results.json.gz').write_bytes(gzip.compress(raw,compresslevel=9,mtime=0))
    print(len(rows),'jobs',len(raw),'bytes uncompressed')

def read(folder=root):
    obj=json.loads(gzip.decompress((folder/'results.json.gz').read_bytes()))
    for name,item in obj.items():
        file=folder/'geometry'/item['geometry']
        data=normalized(file.read_bytes())
        assert digest(data)==item['sha256_lf'],name
        assert item['job']['geometry_sha256'] in {sha256(v).hexdigest() for v in (data,data.replace(b'\n',b'\r\n'))}
        g=json.loads(data)
        ports=g['ports'] if 'ports' in g else {**g['ground'],**g.get('vertical_supply',{}),**g['supply']}
        assert list(item['job']['ports'].items())==list(ports.items()),name
    return {k:Result(record=v) for k,v in obj.items()}
if __name__=='__main__':
    ap=ArgumentParser()
    ap.add_argument('--mapping',type=Path)
    ap.add_argument('--directory',type=Path,default=root)
    ap.add_argument('--show',nargs='*')
    args=ap.parse_args()
    if args.mapping:collect(json.loads(args.mapping.read_bytes()),args.directory)
    cases=read(args.directory)
    print(len(cases),'models checked')
    for key in args.show or []:
        print(key)
        cases[key].show()
