"""hull.jsonl の表: python3 hsum.py [段の並び] [ファイル]"""
import json,sys,collections
S=(sys.argv[1] if len(sys.argv)>1 else "r1a,r3a").split(","); D=collections.defaultdict(dict)
for l in open(sys.argv[2] if len(sys.argv)>2 else "hull.jsonl"): r=json.loads(l); D[r["p"]][r["st"]]=r
f=lambda r: "—" if not r else r["err"][:40] if "err" in r else f'{r["closed"]} ({r["cuts"]}本{"・収束" if r["conv"] else ""}{"・誤 "+str(r["bad"]) if r["bad"] else ""})'
for p,q in sorted(D.items(),key=lambda t:-max([(r.get("closed") or 0) for r in t[1].values()])): print(p," | ".join(f(q.get(s)) for s in S))
