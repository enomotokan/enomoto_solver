"""primal4t の集計: python analysis/primal4t_20261211/summ.py → 問題ごとの 2 腕の比べ (種 1〜3) と、0.2.1 より悪い問題の一覧。
- 行: res_s*.jsonl と res_retake_*.jsonl。取り直しの行 (retake) は同じ (問題, 腕, 種) の元の行と差し替える。
  crash (OOM の -9 が 2 回そろった回) と killed (上限 + 300 秒で打ち切り) は「解なし」と数える (crash は印 C を付ける)。
- 主ギャップ: analysis/primalset_20261211/summ.py の gap (|z − z*| / max(|z|, |z*|)、解なし・符号が逆なら 1)。既知の値は rel240c の solu.json。
- 種ごとの勝ち負け: 主ギャップが小さい方が勝ち (等しければ引き分け、両方 0 で解けた時刻が違っても引き分け)。
- 「0.2.1 より悪い」= 3 種のうち def の負けが勝ちより多く、かつ 2 種以上で負け (依頼の「3 種のうち多数で悪い」)。
- 最初の解の時刻は result.first_solution_time (なければ解なし)。"""
import glob, json, sys
from pathlib import Path
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D.parent / "primalset_20261211"))
from summ import gap  # noqa: E402
PJ = json.loads((D / "problems.json").read_text())
GRP = {p: g for g, ps in PJ.items() for p in ps}
R = {}
for f in sorted(glob.glob(str(D / "res_s*.jsonl"))) + sorted(glob.glob(str(D / "res_retake_*.jsonl"))):
    for l in open(f):
        if not l.strip(): continue
        r = json.loads(l); k = (r["problem"], r["cfg"], r["seed"])
        st = r["result"].get("status")
        if st == "fetch_error": continue
        # 同じ鍵の行は後のもので上書き (OOM の crash は 2 回目の行、取り直しは後に読むので元の行と差し替わる)
        R[k] = r
probs = PJ["nosol"] + PJ["far10"] + PJ["worse021"]


def cell(r):
    if r is None: return "—", None, None
    res = r["result"]; z = res.get("objective"); st = res.get("status")
    g = gap(z, r["problem"])
    ft = res.get("first_solution_time")
    tag = {"optimal": "opt", "time_limit": "", "crash": "C", "killed": "K"}.get(st, st)
    s = ("—" if z is None else f"{z:.6g}") + (f" {tag}" if tag else "") + (f" ({ft:.0f}s)" if ft is not None else "")
    return s, g, ft


worse, better = [], []
print("| 組 | 問題 | 種 | 0.2.1 の 4T (最終値・最初の解の時刻) | 今の既定の 4T | 主ギャップ 0.2.1 / 今 |")
print("|---|---|---|---|---|---|")
for p in probs:
    w = l_ = 0
    for s in (1, 2, 3):
        a, ga, _ = cell(R.get((p, "v021_t4", s))); b, gb, _ = cell(R.get((p, "def_t4", s)))
        if ga is not None and gb is not None:
            if gb > ga + 1e-9: l_ += 1
            elif gb < ga - 1e-9: w += 1
        fmt = lambda g: "?" if g is None else f"{g:.3f}"
        print(f"| {GRP[p]} | {p} | {s} | {a} | {b} | {fmt(ga)} / {fmt(gb)} |")
    if l_ > w and l_ >= 2: worse.append((p, w, l_))
    if w > l_ and w >= 2: better.append((p, w, l_))
print()
print(f"0.2.1 より悪い (3 種の多数で負け) {len(worse)} 問:", ", ".join(f"{p} ({l}敗{w}勝)" for p, w, l in worse))
print(f"0.2.1 より良い (3 種の多数で勝ち) {len(better)} 問:", ", ".join(f"{p} ({w}勝{l}敗)" for p, w, l in better))
for g in PJ:
    ps = PJ[g]
    nv = sum(1 for p in ps for s in (1, 2, 3) if (R.get((p, "v021_t4", s)) or {}).get("result", {}).get("objective") is not None)
    nd = sum(1 for p in ps for s in (1, 2, 3) if (R.get((p, "def_t4", s)) or {}).get("result", {}).get("objective") is not None)
    print(f"組 {g} ({len(ps)} 問 × 3 種): 解あり 0.2.1 {nv}・今 {nd}")
