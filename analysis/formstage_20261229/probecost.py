"""束ごとの比べ (README の設計) の手間の見積もり: python3 probecost.py ログの置き場 [腕 0x]
今の形のログの CUTTK の行 (周ごとの手間) から、「負けた側の k 周」= 本番の始めの k 周の手間とみて、根のカットの手間に対する割合を出す。"""
import glob, os, re, sys, math
R = {}
for f in glob.glob(f"{sys.argv[1]}/*_{sys.argv[2] if len(sys.argv) > 2 else '0x'}.log"):
    t = open(f, errors="replace").read(); b = re.search(r"FORMSTAGE root cuts begin.*", t); e = re.search(r"FORMSTAGE root cuts end.*", t)
    if not b or not e: continue
    # CUTTK の total_tk = 周の始めの、求解の始めからの手間の累計 (選び方の試しは 0 周目の前に済んでいる)。w[k] = 始めの k 周の手間
    c = [float(x) for x in re.findall(r"^CUTTK round \d+ .*?total_tk (\d+)", t[b.end():e.start()], re.M)]
    g = lambda m: float(re.search(r"work (\S+?)[ ,]", m.group(0) + " ").group(1))
    if c: R[os.path.basename(f)] = ([x - c[0] for x in c] + [g(e) - c[0]], g(e) - g(b), c[0] - g(b))
print("問題", len(R))
q = lambda v, a: sorted(v)[min(len(v) - 1, int(a * len(v)))]
print("今の選び方の試しの割合: 平均 %.3f" % (sum(t0 / max(a, 1) for _, a, t0 in R.values()) / len(R)))
for k in (1, 2, 3, 5, 6):
    s = [w[min(k, len(w) - 1)] / max(a, 1) for w, a, _ in R.values()]
    print(f"k={k}: 負けた側 1 つ分の手間 / 根のカットの手間: 中央 {q(s,.5):.3f} 平均 {sum(s)/len(s):.3f} 9 割点 {q(s,.9):.3f} | (1 + 割合) の幾何平均 束 1 つ {math.exp(sum(math.log(1+x) for x in s)/len(s)):.3f} 束 2 つ {math.exp(sum(math.log(1+2*x) for x in s)/len(s)):.3f}")
