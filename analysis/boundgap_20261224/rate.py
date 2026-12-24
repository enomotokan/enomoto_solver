"""根のカットのラウンドごとと、木に入った後の「下界の伸び ÷ 手間 (秒)」。
python3 rate.py <ログの場所> <札の頭>   (例: python3 rate.py logs m_)
伸びは g の減り (|最適値| で割った割合)、手間は求解の秒。最初の根 (再スタートの前) と最初の木だけを見る。
- 根: CUTTK の行 (ラウンドの始めの LP の値と秒)。後 5 ラウンド (それより少なければ全部) と後 10 ラウンドの伸び ÷ 秒
- 根の後: 木の始まりまでの秒 (発見的解法など。下界は伸びない)
- 木: `MIP: ..s nodes` の行の lb (後の最小に下げる。TREETK の lb は目的の定数を二重に足すので使わない)。
  始めの W 秒 (W = カットのループの秒と 20 秒の大きい方) と、最初の木の終わりまで
比 = 木 (終わりまで) ÷ 根の後 5 ラウンド。1 より大きければ、止めた時に木の方が割が良かった。"""
import json, math, re, sys
from pathlib import Path
from logparse import _open, _o
A = Path(__file__).resolve().parents[1]
solu = json.loads((A / "rel240c_20261204/solu.json").read_text())
TK = re.compile(r"CUTTK round (\d+) obj (\S+) tk (\S+) rows \d+ nnz \d+ total_tk (\S+) secs (\S+)")


def read(p):
    """最初の根と最初の木だけ: rounds [(ラウンド, 目的, 秒)]、cs (CUTSTOP)、tstart、tree [(秒, lb)]、ends (再スタートの秒か None)"""
    d = dict(rounds=[], cs=None, tstart=None, tree=[], restart=None); res = None
    for l in _open(p):
        if l.startswith("{\"status"): res = json.loads(l); continue
        if d["restart"] is not None: continue
        if m := re.match(r"MIP: restart (\d+) \(.*\((\d+\.\d+)s\)\s*$", l):
            if d["tstart"] is not None or d["cs"]: d["restart"] = float(m[2])
            continue
        if d["cs"] is None and (m := TK.match(l)): d["rounds"].append((int(m[1]), float(m[2]), float(m[5]))); continue
        if l.startswith("CUTSTOP") and d["cs"] is None:
            c = json.loads(l[8:]); 
            if c["restarts"] == 0: d["cs"] = c
            continue
        if m := re.match(r"TRSTAT: tree start outer \S+ solve (\S+)", l): d["tstart"] = float(m[1]); continue
        if d["tstart"] is not None and (m := _o.match(l)) and "inf" not in m[4]: d["tree"].append((float(m[1]), float(m[4]), int(m[2])))
    # 選び方の比べ (捨てた回) の行を除く: 同じ番号が 2 回出たら後の方、秒が戻る所より前は捨てる
    r = []
    for x in d["rounds"]:
        while r and (r[-1][0] >= x[0] or r[-1][2] > x[2]): r.pop()
        r.append(x)
    d["rounds"] = r; d["res"] = res
    return d


def main(dirn, tag):
    F = lambda x: "-" if x is None or not math.isfinite(x) else f"{x:.2e}"
    print("| 問題 | 止まり方 (ラウンド) | ループ 秒 | 全体の割 | 後10 | 後5 | 木まで 秒 | 木 始めの W 秒 | 木 終わりまで (秒・ノード) | 比 木/後5 |\n|---|---|---|---|---|---|---|---|---|---|")
    for f in sorted(Path(dirn).glob(f"{tag}*_ours.log.gz")):
        p = f.name[len(tag):-len("_ours.log.gz")]; d = read(f); c = d["cs"]
        if not c or not d["rounds"] or p not in solu: print(f"| {p} | - |"); continue
        o = max(1.0, abs(solu[p]["value"])); R = [(k, z, t) for k, z, t in d["rounds"]] + [(c["rounds"], c["obj1"], c["t"])]
        t0 = R[0][2]; rate = lambda a, b: (b[1] - a[1]) / o / max(b[2] - a[2], 1e-3)
        n = len(R); l5, l10, al = (rate(R[max(0, n - 1 - k)], R[-1]) if n > 1 else 0.0 for k in (5, 10, n))
        tr = d["tree"]; w = b = None; info = "-"
        if tr:
            z = []; m = math.inf
            for t, v, nd in reversed(tr): m = min(m, v); z.append((t, m, nd))
            z = z[::-1]; ts = d["tstart"]; root = min(R[-1][1], z[-1][1]) if abs(z[0][1] - R[-1][1]) < .5 * o else z[0][1]
            W = max(20.0, R[-1][2] - t0)
            in_w = [x for x in z if x[0] <= ts + W]
            if in_w: w = max(0.0, in_w[-1][1] - root) / o / max(in_w[-1][0] - ts, 1e-3)
            b = max(0.0, z[-1][1] - root) / o / max(z[-1][0] - ts, 1e-3); info = f"{z[-1][0] - ts:.0f}・{z[-1][2]}"
        q = "-" if b is None else "∞" if l5 <= 0 and b > 0 else "0/0" if l5 <= 0 else f"{b / l5:.2f}"
        print(f"| {p} | {c['reason']} ({c['rounds']}) | {R[-1][2] - t0:.1f} | {F(al)} | {F(l10)} | {F(l5)} | {'-' if d['tstart'] is None else '%.0f' % (d['tstart'] - R[-1][2])} | {F(w)} | {F(b)} ({info}) | {q} |")


if __name__ == "__main__": main(*sys.argv[1:3])
