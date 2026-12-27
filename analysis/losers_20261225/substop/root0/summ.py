"""root0 の集計: python3 summ.py → 問題 × 腕の表 (秒・状態・解・下界・ノード) と、根のサブ MIP の手間・SUBSTOP の停止・受け入れ・再スタートの判定。
サブ MIP の手間は `sub-MIP: … TICKS cpu` の行の合計 (同じ行が 2 度出た分は 1 度に数える)。木の中のサブ MIP も入る。"""
import gzip, json, re
from pathlib import Path
D = Path(__file__).resolve().parent
R = {(r["problem"], r["seed"], r["threads"], r["tag"][:-1]): r for r in map(json.loads, open(D / "res.jsonl"))}
f = lambda v, n=6: "-" if v is None else f"{v:.{n}g}"
def log(r):
    n = f"{r['tag']}_{r['problem']}_s{r['seed']}{'_t4' if r['threads'] == 4 else ''}_ours.log.gz"
    return gzip.open(D / "logs" / n, "rt", errors="replace").read().splitlines()
for p, s, t in sorted({k[:3] for k in R}, key=lambda k: (k[1], list(dict.fromkeys(q[0] for q in R)).index(k[0]), k[2])):
    print(f"\n## {p} {t}T 種 {s}")
    for a in ("def", "ss", "sv", "bdef", "bsv", "bfx", "e", "ef", "eb", "ed", "g", "gf", "gc", "gn", "gh", "gi", "gj", "gd", "k", "kp", "ky", "kb", "kq"):
        r = R.get((p, s, t, a))
        if not r: continue
        x = r["result"]; L = log(r)
        sub = list(dict.fromkeys(l for l in L if re.match(r"MIP: +sub-MIP: ", l)))
        w = [float(m[1]) for l in sub if (m := re.search(r"TICKS cpu ([\d.]+)", l))]
        big = sorted(w, reverse=True)[:4]
        stop = [l for l in L if "SUBSTOP: stopping" in l]
        rs = [l for l in L if "ROOTRESTART2 end" in l]
        inc = [l for l in L if l.startswith("MIP: new incumbent")]
        print(f"{a}: {x['status']} {x['time']:.1f}s 解 {f(x['objective'],10)} 下界 {f(x['bound'],10)} ノード {x['nodes']} | サブ MIP {len(w)} 回 手間 {sum(w):.1f}s (大きい順 {' '.join(f'{v:.1f}' for v in big)}) | 停止 {len(stop)} | 再スタート {sum('restart true' in l for l in rs)}/{len(rs)}")
        for l in stop[:8]: print("    ", l[:230])
        for l in L:
            if re.search(r"root heuristic .*: found|SUBFIX RENS try|parallel sub-MIP|SSCTL|SUBDUP|SUBSTOP: skipping", l): print("     >", l[:210])
        if inc: print("     最後の解:", inc[-1][:120])
