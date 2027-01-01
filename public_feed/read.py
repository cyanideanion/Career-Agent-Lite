"""Check all pilot partitions before emitting normalized JSONL on stdout."""
import hashlib,json,sys
from pathlib import Path
root=Path(sys.argv[1] if len(sys.argv)>1 else '.')
manifest=json.loads((root/'inventory/manifest.json').read_bytes())
expected={'inventory/greenhouse-stripe.jsonl','inventory/ashby-crusoe.jsonl','inventory/lever-hive.jsonl'}
if manifest['schema']!=1 or {b['path'] for b in manifest['boards']}!=expected or len(manifest['boards'])!=3:
    raise ValueError('Unexpected manifest')
seen=set()
out=[]
for b in manifest['boards']:
    data=(root/b['path']).read_bytes()
    if hashlib.sha256(data).hexdigest()!=b['sha256'] or len(data.splitlines())!=b['records']:
        raise ValueError(b['path'])
    for line in data.splitlines():
        r=json.loads(line)
        key=(r['provider'],r['board'],r['posting_id'])
        if key in seen or not r['url'].startswith('https://') or not r['title']:
            raise ValueError(key)
        seen.add(key)
        out.append(line)
print(manifest['collected_utc'],len(out),'verified rows',file=sys.stderr)
sys.stdout.buffer.write(b'\n'.join(out)+b'\n')
