"""core2wide の本番 (res_main.jsonl) を並べる。python analysis/core2wide_20261228/sum.py > analysis/core2wide_20261228/sum.txt
- 主ずれ・双ずれ: 最適値 (rel240c の solu.json) との相対の差。最適が 0 なら差そのもの。
- 越え: core2 のログの途中の行 (`MIP: CORE2: <秒>s used ... rests <n> tree <木の下界> bound <役の下界>`) で、木の下界が有限かつ
  役の下界 > 木の下界 + 1e-9·max(1,|木|) となった最初の秒。「-」は越えなかった。
- 使った: 最後の行の used (役が実際に動いた秒)。休み: 最後の行の rests。cores: 最後の行の cores。
- 違反: 下界が最適値を 1e-6·max(1,|最適|) より越えた (誤り)。"""
import gzip, json, math, re
from pathlib import Path
D = Path(__file__).resolve().parent
S = json.loads((D.parent / "rel240c_20261204/solu.json").read_text())
R = {}
for l in open(D / "res_main.jsonl"):
    if l.strip(): r = json.loads(l); R[(r["problem"], r["tag"])] = r
def num(v): return v if isinstance(v, (int, float)) and math.isfinite(v) and abs(v) < 1e19 else None
PAT = re.compile(r"MIP: CORE2: ([\d.]+)s used ([\d.]+)s rests (\d+) tree (\S+) bound (\S+) .*? cores (\d+) \(avg len ([\d.]+)\)")
def core_log(p):
    f = D / "logs" / f"core2_{p}_s1_t4_ours.log.gz"
    if not f.exists(): return None
    first = None; last = None
    for l in gzip.open(f, "rt", errors="replace"):
        m = PAT.search(l)
        if not m: continue
        t, used, rests, tree, bd, cores, al = m.groups(); tree = float(tree); bd = float(bd)
        if first is None and math.isfinite(tree) and bd > tree + 1e-9 * max(1, abs(tree)): first = float(t)
        last = (float(used), int(rests), int(cores), float(al))
    return first, last
f = lambda v, w, fmt: (fmt % v).rjust(w) if v is not None else "-".rjust(w)
print(f"{'問題':26s} {'腕':5s} {'状態':4s} {'秒':>5s} {'主ずれ':>9s} {'双ずれ':>9s} {'ノード':>7s} {'越え':>6s} {'使った':>6s} {'休み':>4s} {'cores':>6s} 違反")
probs = []
for p, t in R:
    if p not in probs: probs.append(p)
for p in probs:
    s = S.get(p, {}); opt = s.get("value") if s.get("kind") == "opt" else None
    sc = (abs(opt) if abs(opt) > 1e-9 else 1.0) if opt is not None else None
    for tag in ("def", "core2"):
        r = R.get((p, tag))
        if r is None: print(f"{p:26s} {tag:5s} (未測)"); continue
        x = r["result"]; obj, bd = num(x.get("objective")), num(x.get("bound"))
        pg = abs(obj - opt) / sc if obj is not None and opt is not None else None
        dg = abs(opt - bd) / sc if bd is not None and opt is not None else None
        bad = "違反" if (opt is not None and bd is not None and bd > opt + 1e-6 * max(1, abs(opt))) else ""
        st = {"optimal": "opt", "infeasible": "inf", "time_limit": "TL"}.get(str(x.get("status")).lower(), str(x.get("status")))
        cl = core_log(p) if tag == "core2" else None
        fs, last = (cl if cl else (None, None))
        print(f"{p:26s} {tag:5s} {st:4s} {x['time']:5.0f} {f(pg,9,'%.2e')} {f(dg,9,'%.2e')} {x.get('nodes') or 0:7d} {f(fs,6,'%.0f')} "
              f"{f(last[0] if last else None,6,'%.0f')} {f(last[1] if last else None,4,'%d')} {f(last[2] if last else None,6,'%d')} {bad}")
