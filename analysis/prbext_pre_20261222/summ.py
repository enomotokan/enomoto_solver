"""PRBEXT の前処理の洗い出し (run.py の res_*.jsonl) をまとめる。リポジトリの根から:
    python3 analysis/prbext_pre_20261222/summ.py [結果 ...]   (既定 res_*.jsonl を全部)
- 両腕 (def・p0 = PRBEXT=0) が揃った問題で、前処理の秒 (pre。無ければ根の LP に入った時刻 lp_in、それも無ければ返った時刻) を比べる。
- 一覧 1: def の前処理が p0 の 2 倍以上かつ 5 秒以上延びた問題。
- 一覧 2: 上限 (120 秒) を 1 秒より多く越えて返った問題 (どちらの腕でも。killed・crash を含む)。
- 一覧 3: PRBEXT で良くなった問題 (def の前処理が p0 の半分以下かつ 5 秒以上縮んだ、または def だけ解けた)。p0 だけ解けた問題も並べる。"""
import glob, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
files = sys.argv[1:] or sorted(glob.glob(str(D / "res_*.jsonl")))
R = {}
for f in files:
    for l in open(f):
        if l.strip():
            r = json.loads(l); R[(r["problem"], r["arm"])] = r
probs = sorted({p for p, a in R if (p, "def") in R and (p, "p0") in R})
TL = 120


def pre(s):
    for k in ("pre", "lp_in", "lp_out"):
        if s.get(k) is not None: return s[k]
    return s.get("time") or TL + 300


def solved(s): return s.get("status") in ("optimal", "infeasible")


def fmt(s):
    t = s.get("time")
    return f"{s.get('status')} t={t:.1f} pre={s.get('pre')} lp_in={s.get('lp_in')} lp_out={s.get('lp_out')} z={s.get('objective')} bd={s.get('bound')}" if t is not None else f"{s.get('status')} pre={s.get('pre')}"


l1, l2, l3, l4 = [], [], [], []
for p in probs:
    a, b = R[(p, "def")]["result"], R[(p, "p0")]["result"]
    pa, pb = pre(a), pre(b)
    if pa >= 2 * pb and pa - pb >= 5: l1.append(p)
    if any((s.get("time") is None) or s["time"] > TL + 1 for s in (a, b)): l2.append(p)
    if (pb >= 2 * pa and pb - pa >= 5) or (solved(a) and not solved(b)): l3.append(p)
    if solved(b) and not solved(a): l4.append(p)
print(f"揃った問題 {len(probs)} (行 {len(R)})、解けた def {sum(solved(R[(p, 'def')]['result']) for p in probs)} / p0 {sum(solved(R[(p, 'p0')]['result']) for p in probs)}")
for name, L in (("1. PRBEXT で前処理が 2 倍以上かつ 5 秒以上延びた", l1), ("2. 上限を越えて返った (どちらかの腕)", l2),
                ("3. PRBEXT で良くなった (前処理が半分以下かつ 5 秒以上縮んだ、または def だけ解けた)", l3), ("4. p0 だけ解けた", l4)):
    print(f"\n## {name}: {len(L)} 問")
    for p in L:
        print(f"- {p}\n    def: {fmt(R[(p, 'def')]['result'])}\n    p0 : {fmt(R[(p, 'p0')]['result'])}")
