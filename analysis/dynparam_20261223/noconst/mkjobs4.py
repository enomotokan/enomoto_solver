"""束から tau (b1)・cwork・clen (b2) を抜いた後の P58 1T 300 秒 (HEAD5 の仕事 3): python3 mkjobs4.py <種> <前の結果> → jobs4_s<種>.json
版は前の計測と同じ a31a2cbfd の作業木のまま、束の名でなく中身を並べて渡す (この版の b1・b2 は抜く前の中身)。
前の束の道筋 (状態・ノード数) が既定と同じだった問題は、抜いた後も同じとみて前の行を使い回す (ここには入れない)。
変わった問題と、前の 3 腕のどれかが時間切れの問題は、既定も隣で測り直す。"""
import json, sys
seed, prev = int(sys.argv[1]), sys.argv[2]
new = {"b1": "ft,nit,topk,pf1,flip,xb,short,g5,bgmin", "b2": "crow1,cppz,cpass,kfrac,kmax,pool"}
R = {}
for r in map(json.loads, open(prev)):
    if r["seed"] == seed and r["tag"].startswith("NC2_"): R.setdefault(r["problem"], {})[r["tag"][4:]] = r["result"]
assert len(R) == 58 and all(len(v) == 3 for v in R.values())
J = []; nt = 0
for p, v in R.items():
    tl = any(x["status"] != "optimal" and "infeasible" not in x["status"] for x in v.values()); nt += tl
    ch = [a for a in new if tl or (v[a]["status"], v[a]["nodes"]) != (v["def"]["status"], v["def"]["nodes"])]
    if ch: J.append([p, "ours", seed, 300, "NC4_def", {}])
    J += [[p, "ours", seed, 300, "NC4_" + a, {"ENOMOTO_MIP_NOCONST": new[a]}] for a in ch]
json.dump(J, open(f"jobs4_s{seed}.json", "w"))
print("種", seed, "問題", len({j[0] for j in J}), "時間切れ", nt, "本", len(J), "上限の秒", sum(300 if any(x["status"] != "optimal" for x in R[j[0]].values()) else R[j[0]]["def"]["time"] for j in J) // 60, "分")
