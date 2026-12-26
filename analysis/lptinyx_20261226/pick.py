"""LP の屑を捨てる札 (ENOMOTO_LU_TINY_HS=1i・ENOMOTO_LU_BTRAN_TINY=1) の、P58 の外の害と得 (HEAD5 12-26、Ei45) の問題を選ぶ: python3 pick.py → problems.json。
- HEAD5 が名を挙げた 8 問: neos-2075418-temuka・bab6・neos-4532248-waihi・sing326・savsched1・rail01・neos-873061・thor50dday。
- それに、240 問 (rel240f_20261223 の def の行) のうち P58 に入っていない問題から、根の LP の秒 (root_lp_time、def_t4 の行。なければ def_t1) の
  長い順に 20 問。札の結果は見ない (選ぶのに使うのは rel240f の既定の根の LP の秒だけ)。"""
import glob, json
from pathlib import Path
D = Path(__file__).resolve().parent; A = D.parent
NAMED = ["neos-2075418-temuka", "bab6", "neos-4532248-waihi", "sing326", "savsched1", "rail01", "neos-873061", "thor50dday"]
P58 = {l.split()[0] for l in (A / "rowsymh_20261210/p58.txt").read_text().splitlines() if l.strip() and not l.startswith("#")}
rl = {}
for f in sorted(glob.glob(str(A / "rel240f_20261223/res*.jsonl"))):
    for l in open(f):
        r = json.loads(l)
        if r.get("cfg") not in ("def_t4", "def_t1"): continue
        t = r["result"].get("root_lp_time")
        if t is None: continue
        k = r["cfg"]; rl.setdefault(r["problem"], {})[k] = max(t, rl.get(r["problem"], {}).get(k, 0))
key = lambda p: rl[p].get("def_t4", rl[p].get("def_t1", 0))
cand = sorted((p for p in rl if p not in P58 and p not in NAMED), key=key, reverse=True)[:20]
out = {"named": NAMED, "by_root_lp": cand, "root_lp_time": {p: rl[p] for p in cand}, "all": NAMED + cand}
(D / "problems.json").write_text(json.dumps(out, indent=1) + "\n")
print(len(rl), "問の記録から", [(p, round(key(p), 1)) for p in cand])
print("名を挙げた 8 問で P58 に入るもの:", [p for p in NAMED if p in P58], "記録にないもの:", [p for p in NAMED if p not in rl])
