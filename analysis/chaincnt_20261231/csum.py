"""C の集計と、確かめ用の問題の抽選 (種 20261231)。python3 csum.py"""
import json, os, random
D = os.path.dirname(os.path.abspath(__file__)); M = D + "/../reform_20261229/4_mtz/"
J = lambda f: [json.loads(l) for l in open(f)]
C = {r["p"]: r for r in J(D + "/cntc.jsonl") if "err" not in r}
cyc = {r["p"] for f in ("scan.jsonl", "scan_pre.jsonl") for r in J(M + f) if r.get("cyc")}
P20 = "50v-10 brazil3 buildingenergy cryptanalysiskb128n5obj16 leo2 neos-1354092 neos-2746589-doon neos-3216931-puriri neos-848589 nexp-150-20-8-5 proteindesign122trx11p8 radiationm18-12-05 rail01 rail02 sing326 square41 supportcase12 supportcase19".split()
B13 = "academictimetablesmall brazil3 neos-2746589-doon neos-3216931-puriri neos-3988577-wolgan neos-4647030-tutaki neos-848589 nexp-150-20-8-5 peg-solitaire-a3 proteindesign122trx11p8 s250r10 satellites2-40 triptim1".split()
T = {"ア 今の行の外のクリーク": lambda r: r["clq_cols"], "イ ちょうど1つの行": lambda r: r["eq_cols"], "ウ ちょうど1つが2本 (割り当て)": lambda r: r["eq2_cols"], "(参考) 今の行": lambda r: r["set_cols"]}
print(f"数えた {len(C)} 問 (0-1 列の割合で)\n| 構造 | > 0 | >= 0.5 | primal20 (表の 18 問) >0 / >=0.5 | b 型 13 問 >0 / >=0.5 |\n|---|---|---|---|---|")
for k, f in T.items():
    q = lambda S, t: sum(1 for p in S if p in C and (f(C[p]) > 0 if t == 0 else f(C[p]) >= t))
    print(f"| {k} | {q(C, 0)} | {q(C, .5)} | {q(P20, 0)} / {q(P20, .5)} | {q(B13, 0)} / {q(B13, .5)} |")
print(f"| エ 閉路のある弧 | {len(cyc)} | | {len(cyc & set(P20))} | {len(cyc & set(B13))} |")
SEL = "swath1 swath3 neos-5107597-kakapo rocII-5-11 supportcase33 glass4 supportcase26 ic97_potential neos-4338804-snowy traininstance2 brazil3 proteindesign122trx11p8 neos-3216931-puriri sing326 leo2 neos-1354092 nursesched-medium-hint03 supportcase19 50v-10 nexp-150-20-8-5".split()
hard = {r["p"] for r in J(M + "all256.jsonl") if r["status"] == "time_limit"}
rng = random.Random(20261231); left = sorted((hard & set(C)) - set(SEL))
t = rng.sample([p for p in left if p in cyc], 4); c = rng.sample([p for p in left if p not in t and max(C[p]["clq_cols"], C[p]["eq_cols"]) >= .5], 8)
print("確かめ用 巡回:", *t, "\n確かめ用 クリーク:", *c)
json.dump(dict(sel=SEL, chk_tour=t, chk_clq=c), open(D + "/pick.json", "w"), indent=0)
