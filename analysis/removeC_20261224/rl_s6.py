"""s250r10 の根の遅れの切り分け (4T・300 秒・種 1・2、1 本ずつ、腕の順を種で回す): python3 rl_s6.py <先端の作業木> <前の土台の作業木> [種…] → res_rl.jsonl。
腕: rt 先端、rc ROOTLP_CRASH=0、rp POLISH_ROOT=0、rg LCGOBJSTEP=o、rb 前の土台"""
import json, subprocess, sys
T, B = sys.argv[1:3]; A = [("rb", B, {}), ("rt", T, {}), ("rc", T, {"ENOMOTO_MIP_ROOTLP_CRASH": "0"}), ("rp", T, {"ENOMOTO_MIP_POLISH_ROOT": "0"}), ("rg", T, {"ENOMOTO_MIP_LCGOBJSTEP": "o"})]
for s in map(int, sys.argv[3:] or ["1", "2"]):
    for t, w, e in (A if s % 2 else A[::-1]):
        json.dump([["s250r10", s, 300, t, {"THREADS": "4", **e}]], open("jobs_rl.json", "w")); subprocess.run([sys.executable, "run_s6.py", "jobs_rl.json", "res_rl.jsonl", w, "1"], check=True)
