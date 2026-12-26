"""木の分離で、候補を長さで捨てて空振りした割合を既存のログから問題ごとに数える: python3 lencount.py <logs のフォルダ>..."""
import collections, glob, gzip, re, statistics as st, sys
R = collections.defaultdict(list); nf = 0
for d in sys.argv[1:]:
    for f in glob.glob(d + "/**/*.log.gz", recursive=True):
        nf += 1; best = None
        try:
            for l in gzip.open(f, "rt", errors="replace"):
                if "NODESEP stages:" in l: best = max(best or l, l, key=lambda x: int(re.search(r"calls (\d+)", x)[1]))
                m = re.search(r'"nodes": (\d+)', l); 
        except Exception: continue
        if not best: continue
        c = int(re.search(r"separated (\d+)", best)[1]); z = int(re.search(r"no candidates (\d+)", best)[1])
        k = [tuple(map(int, x)) for x in re.findall(r"(\d+)/(\d+)/(\d+)", best)]
        n = f.split("/")[-1]; m = re.search(r"_([^_]+(?:_[^_]+)*?)_t(\d)_s", n)
        if c >= 20 and k: R[re.sub(r"_t\d_s.*", "", n)].append((c, z / c, sum(x[0] for x in k), sum(x[1] for x in k) / max(1, sum(x[0] for x in k))))
print("ログ", nf, "分離 20 回以上の札+問題", len(R))
for p, v in sorted(R.items(), key=lambda t: -st.median(x[3] * x[1] for x in t[1])):
    print(f"{p:60s} {len(v):3d} 回数 {st.median(x[0] for x in v):7.0f} 空振り {st.median(x[1] for x in v):.2f} 候補 {st.median(x[2] for x in v):8.0f} 長さで捨てた {st.median(x[3] for x in v):.2f}")
