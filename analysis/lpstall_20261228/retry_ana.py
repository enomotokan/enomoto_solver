"""cnt.sh のログの LPRETRY (1 回目を捨てて解き直した双対の求解) を問題ごとにまとめる: 捨てた秒と解き直しの秒"""
import gzip, glob, re, os
R = []; N = 0
for f in glob.glob("logs/cnt/*.gz"):
    N += 1; t = gzip.open(f, "rt").read(); g = re.findall(r"LPRETRY m (\d+) (\w+) first secs ([\d.]+) tick [\d.]+ retry secs ([\d.]+)", t)
    if g:
        q = lambda k: [x for x in g if x[1] == k]; S = lambda v, i: sum(float(x[i]) for x in v)
        R.append((S(g, 2) + S(g, 3), os.path.basename(f)[:-7], [(k, len(q(k)), round(S(q(k), 2), 2), round(S(q(k), 3), 2)) for k in ("broken", "singular") if q(k)], max(float(x[2]) + float(x[3]) for x in g)))
R.sort(reverse=True); print(f"{N} 問中 {len(R)} 問、捨てた・解き直した秒の合計 {sum(r[0] for r in R):.1f}"); print("問題 | 秒 (捨てた+解き直し) | (種類, 回数, 捨てた秒, 解き直しの秒) | 1 回の最大")
for r in R[:25]: print(f"{r[1]} | {r[0]:.1f} | {r[2]} | {r[3]:.1f}")
