"""python3 lcgover.py 出力.jsonl: 手元のログ (analysis/ の *.log.gz・*.log・*.err*・*.txt) の `LCG for X s (bank Y s)` で、X >= 10 Y かつ X >= 5 秒の回を数える。
1 ファイル 1 行: 呼び出しの数・秒の計・超えた回の [X, Y, 時刻]。4T の専用スレッドは区切りの行がないので、1T (LCGBANK) だけ。"""
import glob, gzip, json, re, sys, os
R = re.compile(r"LCG for ([\d.]+)s \(bank ([\d.einf]+)s\).*\(([\d.]+)s\)")
out = open(sys.argv[1], "w"); nf = 0
for d, _, fs in os.walk(sys.argv[2] if len(sys.argv) > 2 else "analysis"):
    for f in fs:
        if not f.endswith((".gz", ".log", ".err", ".txt", ".stderr")): continue
        q = os.path.join(d, f); n = 0; tot = 0.0; ov = []
        try:
            with (gzip.open(q, "rt", errors="replace") if f.endswith(".gz") else open(q, errors="replace")) as h:
                for l in h:
                    if "LCGBANK: q" not in l: continue
                    m = R.search(l)
                    if not m: continue
                    x, y, t = float(m[1]), float(m[2]), float(m[3]); n += 1; tot += x
                    if x >= 5 and x >= 10 * y: ov.append([x, y, t])
        except (OSError, EOFError): pass
        if n: out.write(json.dumps({"f": q, "n": n, "secs": round(tot, 2), "over": ov}) + "\n"); nf += 1
print(nf, "本")
