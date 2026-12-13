# sample.sh の抜き取りをまとめる: stacks_sum.py <stacks> [根の関数名]
# 根のカットの周 (root_cut_loop_inner) の中の抜き取りについて、周の関数の中の行 (どこから呼んだか) と、その 1 つ下の関数で数える。
import sys, re, collections
root = sys.argv[2] if len(sys.argv) > 2 else "root_cut_loop_inner"
samples = open(sys.argv[1]).read().split("----\n")
tot = 0; inloop = 0
byline = collections.Counter(); bycallee = collections.Counter(); leaf = collections.Counter()
def fn(l):
    m = re.search(r" in (.+?) \(", l) or re.search(r"^#\d+\s+(\S+) \(", l)
    return m.group(1) if m else l[:60]
def loc(l):
    m = re.search(r" at (\S+:\d+)", l)
    return m.group(1).split("/")[-1] if m else "?"
for s0 in samples:
    if not s0.strip(): continue
    tot += 1
    # スレッドごとに分け、周を含むスレッドを選ぶ
    ths = [t for t in re.split(r"\nThread |^Thread ", s0) if t.strip()]
    fr = []
    for t in ths:
        f = [l for l in t.splitlines() if l.startswith("#")]
        if any(root in l for l in f): fr = f; break
    idx = [i for i, l in enumerate(fr) if root in l]
    if not idx: continue
    inloop += 1
    i = idx[-1]  # いちばん外側の周の枠
    byline[loc(fr[i])] += 1
    callee = fn(fr[i - 1]) if i > 0 else "(周そのもの)"
    bycallee[re.sub(r"<.*?>|::\{closure.*", "", callee)[-80:]] += 1
    # 葉に近いこのクレートの関数
    for l in fr:
        if "_core::" in l or "enomoto" in l:
            leaf[re.sub(r"<.*?>", "", fn(l))[-70:] + " " + loc(l)] += 1; break
print(f"抜き取り {tot}、周の中 {inloop}")
print("== 周の中の行 (どこから呼んだか)")
for k, v in byline.most_common(25): print(f"{v:5d} {100*v/max(inloop,1):5.1f}%  {k}")
print("== 1 つ下の関数")
for k, v in bycallee.most_common(20): print(f"{v:5d} {100*v/max(inloop,1):5.1f}%  {k}")
print("== 葉に近いこのクレートの関数")
for k, v in leaf.most_common(15): print(f"{v:5d}  {k}")
