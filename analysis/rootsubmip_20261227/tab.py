"""python3 tab.py res_a*.jsonl: (問題, 並び) ごとに腕を並べる。1st = 最初の解の秒 (値)、末 = 終わりの値・下界、root = 根のヒューリスティクスの後の時計・手間、RRC・RENS のサブ MIP の始末"""
import gzip, json, re, sys
from pathlib import Path
R = [json.loads(l) for f in sys.argv[1:] for l in open(f)]
O = ["def", "nc", "r", "ncr", "nrp", "nrpb", "ncre", "nrpe", "ncreb", "nrpeb", "nrpek"]; R.sort(key=lambda r: (r["problem"], r["seed"], O.index(r["tag"].split("_")[0])))
g = lambda x, n=8: "-" if x is None else f"{x:.{n}g}"
for r in R:
    q = r["result"]; L = gzip.open(Path(__file__).parent / f"logs/{r['tag']}_{r['problem']}_s{r['seed']}_ours.log.gz", "rt", errors="replace").read()
    i = L.find("MIP: after root heuristics"); m = re.search(r"\(([\d.]+)s\)", L[i:i + 300]) if i >= 0 else None
    src = re.search(r"^MIP: new incumbent (\S+) at node (\d+) \(([\d.]+)s\) \[([^\]]*)\]", L, re.M)
    print(f"{r['problem'][:22]:22} {r["tag"]:9} s{r["seed"]} {q['status'][:6]:6} t {g(q.get('time'),4):>5} n {q.get('nodes')!s:>6} 1st {g(q.get('first_solution_time'),4):>6} {g(q.get('first_solution_objective')):>10} [{src.group(4) if src else ''}] 末 {g(q.get('objective')):>10} bd {g(q.get('bound')):>10} root {m.group(1) if m else '-'} {q.get('warn') or ''}")
    for k in re.finditer(r"^MIP: root heuristic (root reduced cost|RENS|RENS \(LP before cuts\)|LP face)(: .*)$", L[:i] if i > 0 else L, re.M): print("     ", k.group(1) + k.group(2)[:60])
    for k in re.finditer(r"^MIP:   (root reduced cost: .*|HEUR1T r.*|sub-MIP: [^T]*)", L[:i] if i > 0 else L, re.M): print("        ", k.group(1)[:210])
