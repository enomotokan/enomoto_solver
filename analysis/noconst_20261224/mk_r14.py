"""14 個の形 (15 個 − ropmin) の仕事の一覧を作る: python3 mk_r14.py (res_x22b_t1.jsonl の種 5・6 が済んでから)。
種 5・6 は「+b4 の手間が 20 個だけと違う」組だけを走り直す (同じなら ropmin も道筋を変えていない)。両方の腕が +b3 と違っても同じ扱い。種 7〜12 は 2 腕とも走る。"""
import gzip, json, re
L = "../removeC_20261224/logs/"; V = "ENOMOTO_MIP_NOCONST"; B20 = "0,b1,b2,b6,b7"; R14 = {V: B20 + ",b3,b4-ropmin,b9"}
R = {(r["problem"], r["seed"], r["tag"]): r["result"] for r in map(json.loads, open("res_x22b_t1.jsonl"))}
P = list(dict.fromkeys(x[0] for x in json.load(open("jobs_x22b_t1.json"))))
def sig(p, s, t):
    m = re.findall(r"^MIP: TICKS cpu \S+ total (\d+)", gzip.open(f"{L}{t}_{p}_s{s}.log.gz", "rt").read(), re.M); r = R[p, s, t]
    return r["status"], r["nodes"], round(int(m[-1]) / 1e6) if m and r["status"] == "optimal" else 0
def differ(p, s): return R[p, s, "x20"]["status"] != "optimal" or sig(p, s, "x20") != sig(p, s, "g4") or sig(p, s, "g3") != sig(p, s, "x35")
a = [[p, s, 120, "r14", R14] for s in (5, 6) for p in P if differ(p, s)]
b = [[p, s, 120, t, e] for s in range(7, 13) for p in P for t, e in (("x20", {V: B20}), ("r14", R14))]
json.dump(a + b, open("jobs_r14_t1.json", "w")); print("走り直し", len(a), "種 7〜12", len(b))
