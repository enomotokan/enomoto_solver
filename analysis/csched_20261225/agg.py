"""両ソルバーの 1 表と、当方の学習の数え。python3 agg.py > agg.txt
当方の解の時刻は、再スタートのたびに 0 に戻るので TRSTAT の outer - solve を足して全体の時刻に直す。"""
import gzip, json, re
from pathlib import Path
D = Path(__file__).resolve().parent
R = [json.loads(l) for f in ("res_base.jsonl", "res_agg.jsonl") if (D / f).exists() for l in open(D / f)]
BEST = {"csched008": 173, "csched007": 351, "csched008agg": 173, "csched007agg": 351}  # agg = 足し上げた行を足した模型 (mkagg.py)
def log(r):
    t = "" if r["threads"] == 1 else "_t%d" % r["threads"]
    return gzip.open(D / "logs" / f"{r['tag']}_{r['problem']}_s{r['seed']}{t}_{r['solver']}.log.gz", "rt", errors="replace").read()
def sec(s): return float(s.rstrip("s"))
print("| 問題 | T | 種 | 腕 | 秒 | 状態 | 根のLP | 木の前の下界 | 終わりの下界 | 最後の値 | 初解(秒,値) | 最適値+3% | 最適値 | ノード | 最適後のノード | 再スタート |")
print("|" + "---|" * 16)
LC = []
for r in sorted(R, key=lambda r: (r["problem"], r["threads"], r["seed"], r["solver"])):
    x, L, b = r["result"], log(r), BEST[r["problem"]]
    inc = []; rs = 0; nd = 0
    if r["solver"] == "ours":
        off = 0; base = 0; pend = []
        for l in L.splitlines():
            m = re.search(r"TRSTAT: tree start outer ([\d.]+) solve ([\d.]+)", l)
            if m:
                off = float(m[1]) - float(m[2]); inc += [(t + off, v, n) for t, v, n in pend]; pend = []; intree = 1
            m = re.search(r"new incumbent (\S+) at node (\d+) \(([\d.]+)s\)", l)
            if m: inc.append((float(m[3]) + off, float(m[1]), int(m[2])))
            if re.search(r"MIP: restart \d+ \(", l): rs += 1
        rl = x["root_lp_value"]; rb = x["root_bound"]
        LC.append((r, L))
    else:
        rl = rb = None; last = None
        for l in L.splitlines():
            if "Restarting" in l: rs += 1
            m = re.match(r"^ (?:[A-Z] )?\s*(\d+)\s+(\d+)\s+(\d+)\s+([\d.]+)%\s+(\S+)\s+(\S+)\s+\S+.*?([\d.]+)s\s*$", l)
            if not m: continue
            n, bd, sol, t = int(m[1]), float(m[5]), m[6], float(m[7])
            its = re.findall(r"(\d+)\s+[\d.]+s\s*$", l)
            if n == 0:
                if its and int(its[0]) > 0 and rl is None: rl = bd
            if n > 0 and rb is None: rb = bd  # 根のカットの後 = 木に入って初めの表示の下界
            if sol != "inf" and (not inc or float(sol) < inc[-1][1] - 1e-6): inc.append((t, float(sol), n))
    def at(v):
        for t, o, n in inc:
            if o <= v + 1e-6: return t, n
        return None
    a = at(b); g = at(b * 1.03)
    f = lambda q: "-" if q is None else f"{q:.1f}"
    print("|", r["problem"], "|", r["threads"], "|", r["seed"], "|", r["solver"], "|", f"{x['time']:.0f}", "|", x["status"][:10], "|", f(rl), "|", f(rb), "|", f(x["bound"]), "|", f(x["objective"]), "|",
          f"{inc[0][0]:.1f}, {inc[0][1]:.0f}" if inc else "-", "|", f(g and g[0]), "|", f(a and a[0]), "|", x["nodes"], "|", "-" if not a or r["solver"] == "ours" else x["nodes"] - a[1], "|", rs, "|")
print()
for r, L in LC:
    print("##", r["problem"], r["threads"], "T 種", r["seed"])
    for pat in [r"dual proofs and conflicts .*", r"literal conflicts: added.*", r"literal conflict pool: live \d+ len avg \S+", r"CONFBUMP diag \(tid 0\): .*?hist",
                r"LCGBANK leaves.*", r"r3 checks .*? in", r"LCGBANK node: mode .*? to LCG \S+", r"cut pool propagation: calls .*?bounds", r"CLAUSELEN tree->lcg send.*",
                r"LCGTHREAD: .*?\"t_tree\": \S+", r"inference: .*?\(", r"node rows adapt \(NODEROWS_ADAPT\): .*?f now", r"PRELCG tree: .*", r"SMS: .*"]:
        m = re.findall(pat, L)
        if m: print("  -", m[-1][:420])
