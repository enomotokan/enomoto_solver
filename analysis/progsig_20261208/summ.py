"""logs/*.txt (prog.sh の出力) を、前処理の LCG の呼び出しの通し (再スタートと終わりの行) で前・中・後の 3 つに分け、学んだ節の長さ・LBD の
平均 (区切りの中の行の重み付き平均)、衝突 1 回あたりの除いた空間、長さ 1・2 の数を並べる。最後の区切りは閉じる (または止まる) 直前。
python3 analysis/progsig_20261208/summ.py"""
import glob, os, re
pat = re.compile(r"PROG (\w+): conflicts (\d+) restarts \d+ ticks \S+: learned (\d+) len med \S+ mean (\S+) lbd med \S+ mean (\S+) hist \[[^\]]*\] \[([^\]]*)\] space (\S+)")
print("| 記録 | 結果 | 行 | 区切り | 学んだ節 | 長さの平均 | LBD の平均 | 長さ 9 以上の割合 | 衝突あたりの空間 | 長さ 1・2 |")
print("|---|---|---|---|---|---|---|---|---|---|")
for f in sorted(glob.glob(os.path.join(os.path.dirname(__file__) or ".", "logs", "*.txt"))):
    lines = open(f).read().splitlines()
    res = lines[0][7:120] if lines and lines[0].startswith("RESULT") else ""
    st = re.search(r'"status": "(\w+)"', res); tm = re.search(r'"time": ([0-9.]+)', res)
    rs = "%s %.0f 秒" % (st.group(1) if st else "?", float(tm.group(1)) if tm else 0)
    recs = []
    for l in lines:
        m = pat.search(l)
        if m:
            what, conf, n, lm, bm, hist, sp = m.groups()
            h = [int(x) for x in hist.split(",")]
            recs.append((what, int(n), float(lm) if lm != "NaN" else 0, float(bm) if bm != "NaN" else 0, h, float(sp)))
    # 再スタートの行は区切りの中の衝突 (= 学んだ節の数に近い) を持つ。end/closed の行も入れる
    recs = [r for r in recs if r[1] > 0]
    if not recs:
        print("| %s | %s | 0 | | | | | | | |" % (os.path.basename(f)[:-4], rs)); continue
    k = len(recs)
    parts = [recs[: k // 3], recs[k // 3 : 2 * k // 3], recs[2 * k // 3 :]]
    for name, part in zip(["前", "中", "後"], parts):
        if not part:
            continue
        n = sum(r[1] for r in part)
        lm = sum(r[1] * r[2] for r in part) / n
        bm = sum(r[1] * r[3] for r in part) / n
        long_ = sum(r[4][4] + r[4][5] for r in part) / n
        sp = sum(r[5] for r in part) / n
        u12 = sum(r[4][0] + r[4][1] for r in part)
        print("| %s | %s | %d | %s | %d | %.1f | %.2f | %.0f%% | %.3e | %d |" % (os.path.basename(f)[:-4] if name == "前" else "", rs if name == "前" else "", k if name == "前" else 0, name, n, lm, bm, 100 * long_, sp, u12))
