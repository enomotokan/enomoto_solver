"""bighighs_20261201 のログから、木の下界・暫定解・ノード数の時間の動きを抜き出す (当方・HiGHS)。
python curves.py 問題 [ログの置き場] -> 時間ごとの (秒, ノード, 下界, 暫定解) を 30 秒ごとに 1 行。
当方の時刻は再スタートごとに 0 から数え直すので、TRSTAT の outer と「restart N (... ) (秒)」で通しの秒に直す。"""
import gzip, re, sys
from pathlib import Path

p = sys.argv[1]
D = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parent.parent / "bighighs_20261201" / "logs"


def ours():
    rows, off, last = [], 0.0, 0.0
    pat = re.compile(r"MIP:\s+([0-9.]+)s nodes\s+(\d+) open\s+(\d+) lb (\S+) ub (\S+)")
    for ln in gzip.open(D / f"{p}_ours_s1.log.gz", "rt", errors="replace"):
        m = re.search(r"TRSTAT: tree start outer ([0-9.]+) solve ([0-9.]+)", ln)
        if m:
            off = float(m.group(1)) - float(m.group(2))
        m = re.search(r"TRSTAT: due outer ([0-9.]+) solve ([0-9.]+)", ln)
        if m:
            off = float(m.group(1)) - float(m.group(2))
        m = pat.search(ln)
        if m:
            t = float(m.group(1)) + off
            rows.append((t, int(m.group(2)), float(m.group(4)), float(m.group(5))))
    return rows


def highs():
    rows, base = [], 0
    for ln in gzip.open(D / f"{p}_highs_s1.log.gz", "rt", errors="replace"):
        f = ln[1:].split()
        if len(f) >= 12 and ln.rstrip().endswith("s") and f[0].isdigit() and f[1].isdigit():
            try:
                t = float(f[-1].rstrip("s"))
                lb, ub = float(f[4]), float(f[5])
            except ValueError:
                continue
            rows.append((t, int(f[0]), lb, ub))
    return rows


def sample(rows, step=30.0):
    out, nxt = [], 0.0
    for r in rows:
        if r[0] >= nxt:
            out.append(r)
            nxt = (r[0] // step + 1) * step
    if rows and out[-1] is not rows[-1]:
        out.append(rows[-1])
    return out


if __name__ == "__main__":
    for name, rows in (("ours", ours()), ("highs", highs())):
        print(f"## {p} {name}")
        for t, n, lb, ub in sample(rows):
            print(f"{t:7.1f} {n:7d} {lb:.10g} {ub:.10g}")
