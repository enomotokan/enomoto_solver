"""手元に残っている 1 スレッドほかのログから、根の軽い丸め (simple rounding・ZI round・rounding・shifting) が、根の LP からどれだけ遅れて解を出したかを数える。
python scan_shift.py → 標準出力: 遅れ (秒), 根の LP の終わり, 見つけた時刻, 段, それまでの解の有無, ログ"""
import glob, gzip, re, os, sys
from concurrent.futures import ProcessPoolExecutor
os.chdir(os.path.dirname(os.path.abspath(__file__)) + "/..")
def one(f):
    try:
        if os.path.getsize(f) > 30e6: return None
        lp = None; had = False; res = None; seen = False
        for l in (gzip.open(f, "rt", errors="replace") if f.endswith(".gz") else open(f, errors="replace")):
            if lp is None and (m := re.match(r"MIP: root LP [-0-9.e]+ \(\d+ iters, ([\d.]+)s\)", l)): lp = float(m[1]); seen = True
            m = re.match(r"MIP: new incumbent ([-0-9.e]+) at node (\d+) \(([\d.]+)s\) \[(.*)\]", l)
            if m:
                if lp is not None and m[2] == "0" and m[4] in ("simple rounding", "ZI round", "rounding", "shifting"): res = (float(m[3]) - lp, lp, float(m[3]), m[4], had, f); break
                had = True
            if "after root heuristics" in l: break
        return (seen, res)
    except Exception: return None
if __name__ == "__main__":
    from collections import defaultdict
    F = sorted(f for f in glob.glob("*/**/*.log.gz", recursive=True) if re.match(r".*(_202612(2|1[5-9]))", f)); F = F[::max(1, len(F) // int(sys.argv[1]))]
    with ProcessPoolExecutor(1) as e: R = [r for r in e.map(one, F, chunksize=50) if r]
    names = {l.split("/")[-1][:-4] for l in glob.glob("../.miplib_cache/*.mps")} | set(open("rel240g_20261228/problems.json").read().replace('"', " ").replace(",", " ").split())
    G = defaultdict(list)
    for r in R:
        if r[1] and r[1][0] > 3:
            b = os.path.basename(r[1][5]); c = [n for n in names if len(n) > 3 and n in b]
            G[max(c, key=len) if c else b, r[1][4]].append(r[1][0])
    print("ログ", len(F), "根の LP あり", sum(r[0] for r in R), "3 秒以上遅れた", sum(map(len, G.values())))
    for had in (False, True):
        print("それまで解あり" if had else "それまで解なし"); [print(f"  {k[0]:32s} 本数 {len(v):4d} 遅れの中央 {sorted(v)[len(v)//2]:.1f}") for k, v in sorted(G.items(), key=lambda t: -sorted(t[1])[len(t[1])//2]) if k[1] == had]
