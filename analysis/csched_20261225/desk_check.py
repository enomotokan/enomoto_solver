"""desk.py の推論が解を消さないことの確かめ: 実行可能解を 1 つ取り、打ち切り値をその値にして、解に沿った決定を無作為に入れても、
どの推論も解の開始時刻を消さないこと。python3 desk_check.py 問題 解の値の上限 秒"""
import sys, random, runpy, numpy as np, highspy, re
P, TL = sys.argv[1], float(sys.argv[2])
h = highspy.Highs(); h.setOptionValue("output_flag", False); h.setOptionValue("threads", 1); h.setOptionValue("time_limit", TL); h.setOptionValue("random_seed", 2)
h.readModel(f"/home/user/enomoto_solver/.miplib_cache/{P}.mps"); h.run(); v = h.getObjectiveValue(); x = np.array(h.getSolution().col_value); nm = h.getLp().col_names_
print("解の値", v); assert v < 1e9
sys.argv = ["desk.py", P, str(round(v)), "0", "1"]
g = runpy.run_path(str(__file__).replace("desk_check", "desk"), run_name="x")
sol = {}
for j, c in enumerate(nm):
    m = re.fullmatch(r"x#(\d+)#(\d+)", c)
    if m and x[j] > 0.5: sol[g["N"].index(int(m[1]))] = int(m[2])
rng = random.Random(1); bad = {k: 0 for k in g["KINDS"]}; removed = {k: 0 for k in g["KINDS"]}
for q in range(60):
    dom = g["base"].copy()
    for j in rng.sample(range(len(sol)), rng.randrange(0, len(sol))): dom[j] = False; dom[j, sol[j]] = True
    for k in g["KINDS"]:
        y = g["fix"](dom, k)
        if y is None or not all(y[j, s] for j, s in sol.items()): bad[k] += 1
        elif y is not None: removed[k] += int(dom.sum() - y.sum())
print("解を消した回数 (0 が正しい)", bad, "消した候補の合計", removed)
