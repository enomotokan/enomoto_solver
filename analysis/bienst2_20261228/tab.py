"""res.jsonl とログから、並びごとに根の周の数と下界を並べる: python3 tab.py 上限秒 腕 腕 ..."""
import json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; F = Path("/home/user/losers_full/bienst2"); tl = float(sys.argv[1]); arms = sys.argv[2:]; T = {}
for r in map(json.loads, open(D / "res.jsonl")):
    if r["tl"] != tl or r["arm"] not in arms: continue
    x = (F / f"{r['p']}_t{r['th']}_s{r['seed']}_q{r['k']}_tl{r['tl']}_{r['arm']}.log").read_text(errors="replace")
    o = [float(a) for a in re.findall(r"^MIP: cut round \d+: \d+ cuts \(of .*?obj (\S+) \(", x, re.M)]; t = re.search(r"tree start outer (\S+)", x)
    T[str(r["k"]), r["seed"], r["arm"]] = f"{r['root_bound']:.1f} ({len(o)}周 {t[1] if t else '-'}s) 終 {r['bound']:.1f}"
print("| 並び | 種 | " + " | ".join(arms) + " |\n|" + "---|" * (len(arms) + 2))
for k, s in sorted({(k, s) for k, s, _ in T}): print(f"| q{k} | {s} | " + " | ".join(T.get((k, s, a), "-") for a in arms) + " |")
