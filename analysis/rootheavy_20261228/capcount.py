"""手元の 4T のログ (analysis/*/logs/*.gz) から、裏のカットの待ちが秒の上限に着いた走と、その後の余分な待ち (join) を集める。python3 capcount.py"""
import glob, gzip, os, re, sys, collections
os.chdir(os.path.dirname(os.path.abspath(__file__)) + "/../..")
NAMES = [os.path.basename(f)[:-4] for f in glob.glob(".miplib_cache/*.mps") if "__" not in f]
D = collections.defaultdict(list); n = 0; seen = set()
for f in glob.glob("analysis/*/logs/*.gz"):
    try: s = gzip.open(f, "rt", errors="replace").read()
    except Exception: continue
    w = re.findall(r"background cuts: determ: waited ([\d.]+)s \(safety cap ([\d.]+)s, ([^,]+), .*?\), (\d+) rounds", s)
    if not w: continue
    n += 1; seen.add(f)
    j = re.findall(r"background cuts: .*?\(waited ([\d.]+)s", s)
    for i, (a, c, y, r) in enumerate(w):
        x = float(j[i]) - float(a) if i < len(j) else None
        used = bool(re.search(r"background cuts: \d+ rounds, \d+ cut rows \(was", s))
        D[y].append((f, float(a), float(c), int(r), x, used))
print("待ちの行のあるログ", n)
for y, v in D.items(): print(y, len(v), "余分の合計 %.0f 秒" % sum(t[4] or 0 for t in v))
for t in sorted(D["cap"], key=lambda t: -(t[4] or 0))[:60]: print("%-90s 待ち %.1f 上限 %.1f 回 %d 余分 %s 使った %s" % (t[0][9:], t[1], t[2], t[3], None if t[4] is None else round(t[4], 1), t[5]))
# 問題ごと: 上限に着いた走の数、余分の中央値・最大
P = collections.defaultdict(list)
for t in D["cap"]:
    b = os.path.basename(t[0]); m = [q for q in NAMES if q in b] if "NAMES" in globals() else []
    P[max(m, key=len) if m else b].append(t)
import statistics as st
A = collections.Counter()
for f in seen:
    b = os.path.basename(f); m = [q for q in NAMES if q in b]
    if m: A[max(m, key=len)] += 1
R = sorted(((st.median([t[4] or 0 for t in v]), max(t[4] or 0 for t in v), q, len(v), sum(not t[5] for t in v)) for q, v in P.items() if q in A), reverse=True)
print("問題", len(A), "上限に着いた問題", len(R), "余分の最大が 1 秒以上", sum(r[1] >= 1 for r in R), "5 秒以上", sum(r[1] >= 5 for r in R))
for r in sorted(R, key=lambda r: -r[1])[:35]: print("%-28s 着いた %d / ログ %d、余分の中央 %.1f 最大 %.1f、使わなかった %d" % (r[2], r[3], A[r[2]], r[0], r[1], r[4]))
