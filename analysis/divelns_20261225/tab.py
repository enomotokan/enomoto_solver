# 使い方: python3 tab.py res.jsonl ログの置き場 → 腕ごとの解・木での呼び出しの回数と手間 (ALNSBUD の行)
import gzip, json, re, sys
for r in map(json.loads, open(sys.argv[1])):
    q = r["result"]
    t = gzip.open(f"{sys.argv[2]}/{r['tag']}_{r['problem']}_s{r['seed']}_t1.log.gz", "rt").read()
    b = re.findall(r"ALNSBUD: t ([0-9.]+) nodes (\d+) frac \S+ avail \S+ used (\S+) elapsed (\S+)", t)
    imp = re.findall(r'FRAG: t (\S+) .*?label "(tree [^"]*)".*?inc (\S+) status \S+ nodes \d+ obj Some\((\S+)\)', t)
    n = sum(float(o) < float(i) - 1e-6 * max(1, abs(float(i))) for _, _, i, o in imp)
    print(f"| {r['problem']} | {r['seed']} | {r['tag']} | {q['objective']:.8g} | {q['bound']:.8g} | {q['nodes']} | {len(b)} | {float(b[-1][2]) if b else 0:.1f} | {float(b[-1][3]) if b else 0:.0f} | {n} |")
