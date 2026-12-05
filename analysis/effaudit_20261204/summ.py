"""prof/*.json と prof/*.ours.log をまとめる: python summ.py → 標準出力 (tree.md の表)。
XPROF の時間の印は区間の和 (ms)、xcount の印 (c_*・n_*) は回数 (表示 1 ms = 1 回)。"""
import json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
CNT = {"c_dirty", "c_refresh", "n_diffb", "n_lu_ext", "n_lu_ext_fail", "n_lux_basis", "n_lux_border", "n_lux_dense", "n_lux_replay", "n_nocache", "n_rebuild", "n_sib_lu", "n_upd64"}
names = sys.argv[1:] or sorted(p.name[:-5] for p in (D / "prof").glob("*.json"))
print("| 問題 | 自分: ノード / 秒あたり / 反復/ノード | HiGHS: ノード / 秒あたり | 比 (自分/HiGHS) |\n|---|---|---|---:|")
rows = {}
for n in names:
    j = json.loads((D / "prof" / f"{n}.json").read_text())
    o, h = j["ours"], j["highs"]
    to = o.get("time") or o["wall"]; th = h["time"]
    no, nh = o["nodes"] or 0, h["nodes"] or 0
    it = (o.get("lp_iterations") or 0) / max(no, 1)
    print(f"| {n} | {no} / {no/to:.0f} / {it:.1f} ({o['status']}, {to:.0f}s) | {nh} / {nh/th:.0f} ({h['status']}, {th:.0f}s) | {(no/to)/(nh/th) if nh else float('nan'):.2f} |")
    acc = {}
    for l in (D / "prof" / f"{n}.ours.log").read_text().splitlines():
        m = re.match(r"XPROF (\S+)\s+([\d.]+) ms", l)
        if m: acc[m.group(1)] = acc.get(m.group(1), 0) + float(m.group(2))
    rows[n] = (acc, no)
for n, (acc, no) in rows.items():
    tm = {k: v for k, v in acc.items() if k not in CNT}
    tot = sum(tm.values())
    print(f"\n### {n} (区間の和 {tot/1e3:.1f} 秒、ノード {no})\n")
    print("| 区間 | 秒 | 割合 | µs/ノード |\n|---|---:|---:|---:|")
    for k, v in sorted(tm.items(), key=lambda x: -x[1])[:22]:
        print(f"| {k} | {v/1e3:.2f} | {100*v/tot:.1f}% | {1e3*v/max(no,1):.1f} |")
    print("\n回数: " + ", ".join(f"{k} {acc[k]:.0f}" for k in sorted(CNT) if k in acc))
