"""TREEFAST の速さの集計: python speed.py → 標準出力。prof/<問題>.{old,new}.np.log (1T) と .{old4,new4} (4T) を比べる。
秒あたりのノード数 (ノード ÷ 経過秒) と、木の区間の 1 ノードあたりの µs (全体・双対証明・衝突の節・定義域の切替)。"""
import json, re
from pathlib import Path
D = Path(__file__).resolve().parent
PF = {"p_enter", "p_refresh", "p_delta", "p_scan", "p_rowprop", "p_other", "p_conflict", "m_pdual"}
def load(f):
    txt = f.read_text()
    res = next((json.loads(l[7:]) for l in txt.splitlines() if l.startswith("RESULT ")), {})
    tm = {}
    for l in txt.splitlines():
        m = re.match(r"NODEPROF time (\S+)\s+([\d.]+) ms", l)
        if m: tm[m.group(1)] = tm.get(m.group(1), 0) + float(m.group(2))
    return res, tm
for a, b, lab in (("old", "new", "1T"), ("old4", "new4", "4T")):
    print(f"\n### {lab}\n")
    print("| 問題 | 状態 前 / 新 | ノード/秒 前 → 新 (比) | 木 µs/ノード 前 → 新 | 双対証明 µs/ノード 前 → 新 | 衝突の節 µs/ノード 前 → 新 | 切替 µs/ノード 前 → 新 |")
    print("|---|---|---|---|---|---|---|")
    for f in sorted(D.glob(f"prof/*.{a}.np.log")):
        n = f.name[: -len(f".{a}.np.log")]
        g = D / "prof" / f"{n}.{b}.np.log"
        if not g.exists(): continue
        (ro, to), (rn, tn) = load(f), load(g)
        def rate(r): return (r.get("nodes") or 0) / max(r.get("wall") or 1, 1e-9)
        def per(t, r, keys=None):
            v = sum(x for k, x in t.items() if keys is None or k in keys)
            return 1e3 * v / max(r.get("nodes") or 1, 1)
        cells = [f"{per(to, ro, k):.1f} → {per(tn, rn, k):.1f}" for k in (None, PF, {"m_plit"}, {"m_pop"})]
        print(f"| {n} | {ro.get('status')} / {rn.get('status')} | {rate(ro):.0f} → {rate(rn):.0f} ({rate(rn)/max(rate(ro),1e-9):.2f}) | " + " | ".join(cells) + " |")
