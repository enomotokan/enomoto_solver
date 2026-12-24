"""遅れの元の切り分け (HEAD5 の依頼): 束から 1 つずつ抜いた形。1T・300 秒・種 3〜7 → jobs3.json。
qiu: def・b1・b1 から tau を抜く・b2・b2 から cwork / clen を抜く。eil33-2: def・b2・b2 から cwork / clen / 両方を抜く"""
import json
B1 = "ft nit topk pf1 tau flip xb short g5 bgmin".split(); B2 = "cwork clen crow1 cppz cpass kfrac kmax pool".split()
W = lambda b, *o: {"ENOMOTO_MIP_NOCONST": ",".join(x for x in b if x not in o)}
A = {"def": {}, "b1": W(B1), "b1-tau": W(B1, "tau"), "b2": W(B2), "b2-cwork": W(B2, "cwork"), "b2-clen": W(B2, "clen"), "b2-both": W(B2, "cwork", "clen")}
J = [[p, "ours", s, 300, "NC3_" + a, A[a]] for p, arms in (("qiu", "def b1 b1-tau b2 b2-cwork b2-clen"), ("eil33-2", "def b2 b2-cwork b2-clen b2-both")) for s in range(3, 8) for a in arms.split()]
json.dump(J, open("jobs3.json", "w")); print(len(J))
