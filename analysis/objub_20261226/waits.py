"""ログの `TICKPAR waits` の行から、別スレッドを待った手間の主の手間に対する比を並べる。
python3 waits.py <札> <種> [<c を読む札>] : c は、直しの前の版では札 c を付けた走りでしか出ない"""
import glob, gzip, re, sys
from pathlib import Path
L = Path(__file__).resolve().parent.parent / "removeC_20261224/logs"
def read(tag, seed):
    D = {}
    for f in glob.glob(f"{L}/{tag}_*_s{seed}.log.gz"):
        t = gzip.open(f, "rt", errors="replace").read()
        m = re.search(r"TICKPAR waits a (\S+) b (\S+) c (\S+)", t); k = re.findall(r"TICKS cpu \S+ total (\d+)", t)
        D[Path(f).name[len(tag) + 1:].rsplit("_s", 1)[0]] = [float(x) / float(k[-1]) for x in m.groups()] if m and k else None
    return D
if __name__ == "__main__":
    A = read(sys.argv[1], sys.argv[2]); C = read(sys.argv[3], sys.argv[2]) if len(sys.argv) > 3 else A
    print("問題", len(A), "行なし", [p for p in A if A[p] is None])
    R = {p: A[p][:2] + [(C.get(p) or [0, 0, 0])[2]] for p in A if A[p]}
    for i, c in enumerate("abc"):
        v = sorted(((r[i], p) for p, r in R.items()), reverse=True)
        print(c, "働いた", sum(x > 0 for x, _ in v), "1% 以上", sum(x >= .01 for x, _ in v), "10% 以上", sum(x >= .1 for x, _ in v))
        print("  ", " ".join(f"{p}:{x:.3f}" for x, p in v[:16]))
    print("どれか働いた", sum(any(r) for r in R.values()), "どれか 1% 以上", sum(max(r) >= .01 for r in R.values()), "どれか 10% 以上", sum(max(r) >= .1 for r in R.values()))
