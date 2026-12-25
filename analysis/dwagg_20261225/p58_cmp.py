"""P58 の 3 つの腕 (def・dw・diveL) を比べる: python3 p58_cmp.py ログの置き場
どちらも時間内に終わった問題は答えとノード数を、時間切れは記録の「new incumbent ... at node」の並びの共通部分を比べる (並列 4 なので秒は比べない)"""
import json, gzip, re, sys
R = {(r["problem"], r["tag"]): r["result"] for r in map(json.loads, open("res_p58.jsonl"))}; L = sys.argv[1]
def log(p, t): return gzip.open(f"{L}/{t}_{p}_s1_t1.log.gz", "rt", errors="replace").read()
def inc(s): return re.findall(r"new incumbent (\S+) at node (\d+)", s)
ps = sorted({p for p, _ in R})
for arm in ("dw", "diveL"):
    same = []; diff = []
    for p in ps:
        a, b = R[p, "def"], R[p, arm]; la, lb = log(p, "def"), log(p, arm); ia, ib = inc(la), inc(lb); n = min(len(ia), len(ib))
        done = a["status"] == b["status"] and a["status"] not in ("time_limit",)
        ok = (a["objective"], a["nodes"]) == (b["objective"], b["nodes"]) if done else ia[:n] == ib[:n]
        (same if ok else diff).append(p)
        if not ok or a["status"] != b["status"]: print(arm, p, "|", a["status"], a["objective"], a["bound"], a["nodes"], "|", b["status"], b["objective"], b["bound"], b["nodes"], "|", round(a["time"], 1), round(b["time"], 1))
    print("==", arm, "同じ", len(same), "違う", len(diff))
print("== 検出")
for p in ps:
    s = log(p, "dw"); m = re.search(r"DWBOUND start: (.*?), work (\S+) of root (\S+) \((\S+)s\)", s)
    if m: print(p, "|", m[1], "| 検出/根の手間 %.2f%%" % (100 * float(m[2]) / max(float(m[3]), 1e-9)), m[4] + "s")
