"""res*.jsonl を集計する: python analysis/components_20261201/summ.py → 標準出力 (summ.txt に写す)。
COMP の行を読み、前処理の前・後・再スタートの後のそれぞれで、2 列以上の成分が 2 つ以上ある問題 (「分かれる」) を数え、
最大の成分の割合の分布と、分かれる問題の表を出す。"""
import glob, json, re
from pathlib import Path
D = Path(__file__).resolve().parent
PAT = re.compile(r"COMP: restarts (\d+) (.*?): rows (\d+), cols (\d+), free cols (\d+) \(int (\d+)\); components>=2 (\d+) \(with int (\d+)\), largest (\d+) \(([\d.]+)\), singletons (\d+) \(int (\d+)\); top \[(.*?)\]; ([\d.]+) s")
rows = {}
for f in sorted(glob.glob(str(D / "res*.jsonl"))):
    for l in open(f):
        if l.strip():
            r = json.loads(l); rows[r["problem"]] = r
def parse(line):
    m = PAT.match(line)
    if not m:
        return None
    g = m.groups()
    return {"restarts": int(g[0]), "stage": g[1], "rows": int(g[2]), "free": int(g[4]), "int": int(g[5]), "k": int(g[6]), "kint": int(g[7]),
            "largest": int(g[8]), "frac": float(g[9]), "single": int(g[10]), "single_int": int(g[11]), "top": g[12], "secs": float(g[13])}
def kind(c):
    return "before" if c["stage"].startswith("before") else ("after" if c["restarts"] == 0 else "restart")
out = []
stat = {"before": [], "after": [], "restart": []}
tab = []
maxsecs = 0.0
for p, r in rows.items():
    cs = [c for c in (parse(x) for x in r["comp"]) if c]
    for c in cs:
        maxsecs = max(maxsecs, c["secs"])
    by = {}
    for c in cs:
        by.setdefault(kind(c), []).append(c)
    for k in ("before", "after"):
        if k in by:
            stat[k].append((p, by[k][0]))
    if "restart" in by:
        stat["restart"].append((p, by["restart"][-1]))
    split = [c for c in cs if c["kint"] >= 2]
    if split:
        tab.append((p, r, cs))
n = len(rows)
st = {}
for r in rows.values():
    s = str(r["result"].get("status")); st[s] = st.get(s, 0) + 1
out.append(f"問題 {n} (240 問のうち {sum(r['in240'] for r in rows.values())}、P {sum(r['inP'] for r in rows.values())})、状態 {st}")
out.append(f"成分を数える時間の最大 {maxsecs:.4f} 秒")
for k, name in (("before", "前処理の前"), ("after", "前処理の後"), ("restart", "最後の再スタートの後")):
    L = stat[k]
    sp = [x for x in L if x[1]["kint"] >= 2]
    bal = [x for x in sp if x[1]["frac"] <= 0.9]
    bal2 = [x for x in sp if x[1]["frac"] <= 0.5]
    out.append(f"{name}: 行あり {len(L)} 問、整数列を含む 2 列以上の成分が 2 つ以上 {len(sp)} 問 (P {sum(rows[p]['inP'] for p, _ in sp)})、"
               f"そのうち最大の成分が 90% 以下 {len(bal)} 問、50% 以下 {len(bal2)} 問")
out.append("")
out.append("分かれる問題 (どれかの段階で、整数列を含む 2 列以上の成分が 2 つ以上): 問題 | P | 状態 | 時間 | 段階ごとの「成分数 (整数を含む) 最大の割合 上位の 列/整数」")
for p, r, cs in sorted(tab, key=lambda t: min(c["frac"] for c in t[2] if c["kint"] >= 2)):
    desc = "; ".join(f"{kind(c)}{c['restarts'] if kind(c)=='restart' else ''} {c['k']}({c['kint']}) {c['frac']:.3f} [{c['top']}]" for c in cs)
    out.append(f"{p} | {'P' if r['inP'] else ''} | {r['result'].get('status')} | {r['result'].get('time') and round(r['result']['time'],1)} | {desc}")
print("\n".join(out))
