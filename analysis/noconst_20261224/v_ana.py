# 値を消す前の版 (値を消す札入り、v_old) と消した後の版の既定 (v_new) の 1T の道筋の一致。引数: v_old.jsonl v_new.jsonl
import gzip, json, re, sys
D = {}
for f in sys.argv[1:3]:
    for l in open(f):
        r = json.loads(l); x = r['result']; t, p = r['tag'], r['problem']
        m = re.findall(r'^MIP: TICKS cpu \S+ (.*)', gzip.open(f"../removeC_20261224/logs/{t}_{p}_s1.log.gz", 'rt').read(), re.M)
        D.setdefault(p, {})[t] = (x['status'], x.get('nodes'), x.get('objective'), m[-1] if m else None)
b = [p for p, v in D.items() if v.get('v_old') != v.get('v_new')]
print(len(D), '問 違い', len(b)); [print(p, *(f'\n   {k} {v}' for k, v in D[p].items())) for p in b]
