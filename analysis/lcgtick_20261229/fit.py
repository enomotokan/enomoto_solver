"""LCGTK の行 (貯えの LCG の 1 回) から、問題ごとに 実時間 ÷ 数えた秒 と、葉の LP を木の重みで数えたときの比、数えた秒の内訳を出す: python fit.py [腕]"""
import glob, gzip, json, math, os, re, sys
import numpy as np
an = sys.argv[1] if len(sys.argv) > 1 else "def"
W = np.array([3.48, 5.55, 31.7, 84.0, 16.6, 235.0, 9063.0, 2.11, 2.11]) * 1e-9
X = np.array([2.843, .809, 1018.0, 121.0, 1.826, 7.545, 10.1, 4.988, -3.48, 2927.0, -1.994, -1.44, 9.252, 13.364, 1.994]) * 1e-9
LPR = [0, 6, 7, 8]; LPX = [8, 9, 10, 11, 14]
def load(f):
    r = []
    for l in gzip.open(f, "rt"):
        m = re.match(r"LCGTK: wall ([\d.]+) raw \[(.*?)\] lx \[(.*?)\]", l)
        if m: r.append((float(m[1]), np.array(eval("[" + m[2] + "]"), float), np.array(eval("[" + m[3] + "]"), float)))
    return r
def parts(r):
    w = sum(a[0] for a in r); R = sum(a[1] for a in r); L = sum(a[2] for a in r); lp = (W[LPR] * R[LPR]).sum() + (X[LPX] * L[LPX]).sum(); full = (W[LPR] * R[LPR]).sum(); al = (W * R).sum() + (X * L).sum()
    return w, al, lp, full, al - lp, R, L
if __name__ == "__main__":
    T = []
    for f in sorted(glob.glob(f"res/{an}/*.gz")):
        r = load(f)
        if not r: continue
        w, al, lp, full, oth, R, L = parts(r)
        if w >= 0.5: T.append((w / al, os.path.basename(f)[:-3], len(r), w, al, lp, full, oth, w / (oth + full), L[14] / max(R[7], 1), R[6]))
    T.sort(reverse=True); g = lambda k: (math.exp(np.mean([math.log(t[k]) for t in T])), np.std([math.log(t[k]) for t in T]))
    print(f"0.5 秒以上 {len(T)} 問、2 倍以上 {sum(t[0] >= 2 for t in T)}、半分以下 {sum(t[0] <= .5 for t in T)}; 比の幾何平均・log の標準偏差: 今 {g(0)}, LP を木の重みで {g(8)}")
    print("| 問題 | 回 | 実 (秒) | 数え (秒) | 実 ÷ 数え | 数えの LP 分 | LP を木の重みで | LP 以外 | 実 ÷ (LP を木の重み) | LU のうち組み立て |\n|---|---|---|---|---|---|---|---|---|---|")
    for t in T: print(f"| {t[1]} | {t[2]} | {t[3]:.2f} | {t[4]:.2f} | {t[0]:.2f} | {t[5]:.2f} | {t[6]:.2f} | {t[7]:.2f} | {t[8]:.2f} | {t[9]:.2f} |")
