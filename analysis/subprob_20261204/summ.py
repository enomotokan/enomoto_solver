"""res.jsonl とログ (logs/名前_{node,pre}.log) から、部分問題ごとの表を作る → summ.txt。
- 固定: 書き出したときの固定された整数列の割合 (nfix / nint)。
- 大きさ: 根の LP の大きさ (ログの `MIP: root LP size: rows R, free columns C, nonzeros N`)。node と pre の両方で同じ物差し。
- 前処理の秒: 根の LP を始めた秒 (`MIP: solving the root LP (t s)`、ほぼ前処理の終わり)。
- クリーク: `CUTMIX clique edges total` の最後の値。
- 時間・ノード: 解いた秒 (時間切れは SUB_TL) とノード数。"""
import json, re
from pathlib import Path
D = Path(__file__).resolve().parent
rows = {}
for r in map(json.loads, open(D / "res.jsonl")):
    rows.setdefault(Path(r["file"]).stem, {})[r["how"]] = r


def logv(name, how):
    t = (D / "logs" / f"{name}_{how}.log").read_text()
    sz = re.search(r"MIP: root LP size: rows (\d+), free columns (\d+), nonzeros (\d+)", t)
    st = re.search(r"MIP: solving the root LP \(([\d.]+)s\)", t)
    cq = re.findall(r"CUTMIX clique edges total (\d+)", t)
    return (tuple(map(int, sz.groups())) if sz else None, float(st.group(1)) if st else None, int(cq[-1]) if cq else None)


out = []
out.append("| 問題 | 深さ | 固定 | node の大きさ (行/列/非零) | pre の大きさ | 縮み (非零) | pre の前処理秒 | node の前処理秒 | クリーク node/pre | node 秒 (ノード) | pre 秒 (ノード) | pre/node 秒 |")
out.append("|---|---:|---:|---|---|---:|---:|---:|---|---|---|---:|")
for name, d in rows.items():
    if "node" not in d or "pre" not in d:
        continue
    m = d["pre"]
    sn, tn, cn = logv(name, "node")
    sp, tp, cp = logv(name, "pre")
    rn, rp = d["node"]["result"], d["pre"]["result"]
    def tt(r):
        s = r.get("status", "?")
        return f"{r.get('time', 0):.1f}{'' if s in ('optimal', 'infeasible') else ' t'} ({r.get('nodes')})"
    shrink = f"{100 * (1 - sp[2] / sn[2]):.0f}%" if sn and sp and sn[2] else "-"
    ratio = rp.get("time", 0) / max(rn.get("time", 0), 1e-3)
    out.append(f"| {m['problem']} | {m['depth']} | {100 * m['nfix'] / max(m['nint'], 1):.0f}% | {'/'.join(map(str, sn)) if sn else '- (根の LP 前に閉じた)'} | {'/'.join(map(str, sp)) if sp else '- (根の LP 前に閉じた)'} | {shrink} | {tp if tp is not None else '-'} | {tn if tn is not None else '-'} | {cn}/{cp} | {tt(rn)} | {tt(rp)} | {ratio:.2f} |")
(D / "summ.txt").write_text("\n".join(out) + "\n")
print("\n".join(out))
