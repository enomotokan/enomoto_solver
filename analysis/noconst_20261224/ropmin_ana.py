"""根の目的のプロービング (ROOT_OBJ_PROBE) の行を既定の走のログから集める: python3 ropmin_ana.py [ログの正規表現]
既定で走った回 (候補 500 以上) と、候補の数の下限だけで省かれた回 (ギャップ 0.05 以下・候補 1〜499) を問題ごとに数える。"""
import collections, glob, gzip, os, re, sys
pat = re.compile(sys.argv[1] if len(sys.argv) > 1 else r"^(p58_def|p10_def|n1t_def|n4t_def|n6t_def|nhm_def|nbg_def|nsv_def|scr_def)_")
D = collections.defaultdict(lambda: [0, 0, 0, 0]); S = collections.defaultdict(set); G = {}; runs = []
for f in sorted(glob.glob("logs/*.gz")):
    b = os.path.basename(f)
    if not pat.match(b): continue
    m = re.match(r"[a-z0-9]+_[a-z0-9]+_(.+?)_s(\d+)_(t\d_)?", b); p = m[1]; S[p].add((b.split("_")[0], m[2]))
    for l in gzip.open(f, "rt", errors="replace"):
        if "root objective probing: skipped" in l:
            g, c = float(re.search(r"gap ([-\d.e+]+)", l)[1]), int(re.search(r"(\d+) fractional", l)[1])
            D[p][0] += 1
            if g <= 0.05 and 0 < c < 500: D[p][1] += 1
        elif "root objective probing: gap" in l:
            D[p][2] += 1; runs.append((b[:-15], l.strip()[:230]))
        elif "root objective probing proved" in l: D[p][3] += 1
print("問題 | 走 | 省いた回 | うち候補の下限だけで省いた回 | 走った回 | 証明")
for p, v in sorted(D.items(), key=lambda t: -t[1][1]):
    if v[1] or v[2]: print(p, "|", len(S[p]), "|", " | ".join(map(str, v)))
print("下限だけで省かれた問題", sum(v[1] > 0 for v in D.values()), "/", len(S), " 走った問題", sum(v[2] > 0 for v in D.values()))
for r in runs[:25]: print(*r)
