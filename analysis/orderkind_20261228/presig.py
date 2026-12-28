"""前処理の段ごとの印を取り、×1 と q3 が最初に分かれる段を出す。python3 presig.py > presig.txt
×1 は 2 回 (秒の打ち切りの揺れを見る)、q3 は 1 回。根の LP の前 (SHRINK presolve end) で止める。2 本並列、道筋の比べだけで秒は使わない。"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
W = "/home/user/es_ok"; C = "/home/user/enomoto_solver/.miplib_cache/"
def run(q):
    e = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
    e.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=W + "/python", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_DIAG_PRESIG="1", **({"ENOMOTO_MIP_ORDINV": sys.argv[1]} if len(sys.argv) > 1 else {}))
    p = subprocess.Popen(["/home/user/vb/bin/python", W + "/scripts/run_miplib_benchmark.py", "--worker-ours", C + q + ".mps", "--time-limit", "60", "--threads", "1"], env=e, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", cwd="/")
    L = []; end = "前処理の中で終わり"
    for l in p.stdout:
        m = re.match(r"PRESIG (.*) rows (\d+) cols (\d+) nnz (\d+) sig (\w+)", l)
        if m: L.append(m.groups())
        if "MIP: SHRINK presolve end" in l: end = "根の LP へ"; p.kill(); break
    p.stdout.close(); p.wait(); return L, end
def first(a, b):
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y: return i
    return None if len(a) == len(b) else min(len(a), len(b))
ps = json.load(open("problems1.json"))["scat"]; Q = [p + v for p in ps for v in ("", "", "__q3")]
with ThreadPoolExecutor(2) as ex: R = list(ex.map(run, Q))
json.dump({f'{q}#{i % 3}': r for i, (q, r) in enumerate(zip(Q, R))}, open(f"presig_raw{sys.argv[1] if len(sys.argv) > 1 else str()}.json", "w"), ensure_ascii=False)
sz = lambda x: f"{x[1]}/{x[2]}/{x[3]}"
for i, p in enumerate(ps):
    (a, ea), (a2, _), (b, eb) = R[3 * i: 3 * i + 3]; w = first(a, a2); d = first(a, b)
    s = "最後まで同じ" if d is None else f"分かれた段: {b[d][0] if d < len(b) else '(q3 は終わり)'} [{d + 1} 番目 / {len(a)}]、行/列/非零 ×1 {sz(a[d]) if d < len(a) else '-'} q3 {sz(b[d]) if d < len(b) else '-'}"
    print(f"{p} | {s} | 終わり ×1 {ea}・q3 {eb}、最後の問題 {'同じ' if a[-1][1:] == b[-1][1:] else '違う'} {sz(a[-1])} {sz(b[-1])} | ×1 の 2 回: {'同じ' if w is None else '違う ' + str(w + 1) + ' 番目 ' + a[min(w, len(a) - 1)][0]}", flush=True)
