"""既存の 4T のログ (12-26〜28) から: 再スタートのあった走の LCG 専用スレッドの求解ごとの秒と、PRECHAIN のまとめの受け取りの数。
python3 old4t.py ログの一覧のファイル"""
import gzip, json, re, sys, collections
H = json.load(open("../rltcount_20261228/problems.json")); N = sorted(set(H["all"]), key=len, reverse=True)
inj = collections.defaultdict(list); gs = collections.Counter()
R = re.compile(r"injected (\d+), last tightened bounds (\d+)")
for f in open(sys.argv[1]).read().split():
    n = next((n for n in N if n in f.rsplit("/", 1)[1]), None)
    if not n: continue
    try:
        for l in gzip.open(f, "rt", errors="replace"):
            if l.startswith("MIP: PRECHAIN summary"):
                m = R.search(l)
                if m: inj[n].append((int(m[1]), int(m[2])))
            elif "GSHARE f:" in l: gs[n] += 1
    except EOFError: pass
print("PRECHAIN のまとめのある走", sum(map(len, inj.values())), "問", len(inj))
print("主の暫定解・他スレッドの解を入れた走", sum(a > 0 for v in inj.values() for a, _ in v), " 境界を締めた走", sum(b > 0 for v in inj.values() for _, b in v))
print("問の数: 暫定解", sum(any(a for a, _ in v) for v in inj.values()), "境界", sum(any(b for _, b in v) for v in inj.values()))
print("GSHARE f の行", dict(gs))
