"""2 つの腕のログを秒を落として比べ、道筋の行 (節点の経過・暫定解・再スタート・カットのループ) が最初に食い違う所を出す。python3 logdiv.py 腕a 腕b 問題_種 ..."""
import gzip, re, sys
KEY = re.compile(r"^MIP: (cut loop done|restart \d|restart check|new incumbent|cut round \d+: \d+ cuts)"); NUM = re.compile(r"\(?[\d.]+s\)?|sep [\d.]+s|root LP [\d.]+")
def L(a, q):
    return [NUM.sub("", l.strip()) for l in gzip.open(f"logs_ub/{a}_{q}_ours.log.gz", "rt", errors="replace") if KEY.match(l)]
a, b = sys.argv[1:3]
for q in sys.argv[3:]:
    x, y = L(a, q), L(b, q); n = min(len(x), len(y)); i = next((i for i in range(n) if x[i] != y[i]), None)
    print(q, len(x), len(y), "同じ (短い方まで)" if i is None else f"食い違い {i} 行目: {x[i][:90]} | {y[i][:90]}")
