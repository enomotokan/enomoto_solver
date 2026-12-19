"""rel240c の 28 問の行を並べる: python rows.py > rows.txt"""
import json,glob
from pathlib import Path
D=Path(__file__).resolve().parent; R0=D.parent/"rel240c_20261204"
P="app1-2 bab2 bab6 cmflsp50-24-8-8 cryptanalysiskb128n5obj14 cryptanalysiskb128n5obj16 csched008 germanrr gfd-schedulen180f7d50m30k18 highschool1-aigio irish-electricity neos-1354092 neos-2746589-doon neos-3402454-bohle neos-3656078-kumeu neos-5104907-jarama ns1644855 ns1952667 peg-solitaire-a3 physiciansched3-3 rail01 rail02 rd-rplusc-21 s100 square47 supportcase19 supportcase22 triptim1".split()
R={}
for f in sorted(glob.glob(str(R0/"res_s*.jsonl")))+[str(R0/"res_retake_doon0.jsonl")]:
    for l in open(f):
        r=json.loads(l); R[(r["problem"],r["cfg"])]=r
if __name__=="__main__":
  for p in P:
    print(p)
    for c in ("def_t1","def_t4","v021_t1","v021_t4"):
        r=R.get((p,c)); x=r["result"]
        g=lambda k:x.get(k)
        print(f"   {c}: {str(g('status'))[:8]} obj={g('objective')} first={g('first_solution_time') and round(g('first_solution_time'))} rlp={g('root_lp_time') and round(g('root_lp_time'))} rb={g('root_bound')} n={g('nodes')} rss={r['max_rss_mb']} shard={r['shard']}")
