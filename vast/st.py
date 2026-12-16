import json, sys
try: d = json.load(open(sys.argv[1]))
except Exception: d = {}
if isinstance(d, dict) and 'instances' in d: d = d['instances'] if isinstance(d['instances'], dict) else (d['instances'] or [{}])[0]
p = ((d.get('ports') or {}).get('8000/tcp') or [{}])
print(d.get('public_ipaddr') or '-', p[0].get('HostPort', '-'), d.get('actual_status') or '-')
