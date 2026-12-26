"""既定の腕のログから、再スタートの後の根 (restarts >= 1) の ROOTRESTART2 の判定のうち、暫定解が無いか、知っている解 (それまでのログの暫定解の
最良) より悪い解で w を出した回を数える。RR2UB の行がある版 (2026-12-26 から) ではその行の打ち切り値を使う。
python3 count_rr2ub.py ログ.log.gz ...: 走ごとに 判定の数・当たる数・通った数・知っている解の値なら逆になる数 (判定を 1 つずつ見た数)。"""
import gzip, re, sys, collections
T = re.compile(r"tree work: ([\d.]+)s \((.*?); root LP (\S+), root bound (\S+), incumbent (\S+), cut loop ([\d.]+)s, left ([\d.]+)")
V = re.compile(r"MIP: ROOTRESTART2 (.*?): next stage ([\d.]+)s x shrink ([\d.]+) vs restart cost ([\d.]+)s.*restart (true|false)")
S = collections.Counter(); hit = {}
for f in sys.argv[1:]:
    r = 0; best = float("inf"); w = None; cut = None; c = collections.Counter()
    for l in gzip.open(f, "rt", errors="replace"):
        if l.startswith("MIP: restart ") and (m := re.match(r"MIP: restart (\d+) \(", l)): r = int(m[1]); cut = None
        elif "SHRINK" in l and (m := re.search(r"incumbent (-?[\d.]+e?[-+]?\d*)", l)): best = min(best, float(m[1]))
        elif "MIP: RR2UB: cutoff" in l: cut = float(l.split()[3])
        elif m := T.search(l):
            w = m
            if (z := float(m[5])) < best: best = z
        elif (m := V.search(l)) and w and r >= 1 and m[1] != "expected":
            c["判定"] += 1; a, b, z, t, left = float(w[3]), float(w[4]), float(w[5]), float(w[6]), float(w[7])
            u = cut if cut is not None else best
            if not (z > u + 1e-6 * max(1, abs(u))): continue
            c["当たる"] += 1; go = m[5] == "true"; c["通った"] += go
            if b > a and u < float("inf"): c["逆になる"] += go != (min(t * max(u - b, 0) / (b - a), left) * float(m[3]) >= float(m[4]))
    S["走"] += 1; S["再スタートあり"] += r > 0; S["判定のある走"] += c["判定"] > 0; S["当たる走"] += c["当たる"] > 0; S["逆になる走"] += c["逆になる"] > 0
    if c["当たる"]: print(f.split("/")[-1], r, dict(c))
print(dict(S))
