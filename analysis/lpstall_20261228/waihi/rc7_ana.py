"""rc7.sh などの集計: python3 rc7_ana.py [札の頭 rc]。根のカットの周回の終わりの周・値・実時間、反転と主単体の本数・最大・計、重い LP (反復 2 万以上)"""
import glob, gzip, re, sys
print("| 走 | 見えた最後の周 | 値 | 周回の秒の最大 | 反転 本・最大の反復・計の秒 | 主単体 本・計の秒 | 反復 2 万以上の LP (反復, 秒) | 根のループの終わり |\n|---|---|---|---|---|---|---|---|")
for f in sorted(glob.glob(f"logs/{sys.argv[1] if len(sys.argv) > 1 else 'rc'}*.log.gz")):
    t = gzip.open(f, "rt", errors="replace").read()
    r = re.findall(r"^MIP: cut round (\d+): \d+ cuts .*?obj (\S+) \(([\d.]+)s\)", t, re.M); fl = [(int(a), float(b)) for a, b in re.findall(r"^LPFLIP m \d+ cols \d+ iters (\d+) secs ([\d.]+)", t, re.M)]
    pr = [float(x) for x in re.findall(r"^LPRANGE .*? ranged true .*?secs ([\d.]+)", t, re.M)]; hv = [(int(a), float(b)) for a, b in re.findall(r"^LPLONG .*? iters (\d+) tick \S+ secs ([\d.]+)", t, re.M) if int(a) >= 20000]
    end = re.search(r"^MIP: cut loop done.*", t, re.M)
    print(f"| {f[5:-7]} | {r[-1][0] if r else '-'} | {float(r[-1][1]) if r else 0:.4f} | {max((float(x[2]) for x in r), default=0):.0f} | {len(fl)}・{max((a for a, _ in fl), default=0)}・{sum(b for _, b in fl):.1f} | {len(pr)}・{sum(pr):.2f} | {hv} | {end[0][:110] if end else 'なし'} |")
