"""x_B の更新 (ENOMOTO_T_XB_FAST) と LU の消去の探索 (ENOMOTO_LU_ELIM_SEARCH) の腕の比べ (道筋同じ・秒だけ):
python3 xbab.py <版> <LP の置き場 (整数の印なし)> <秒> <回数> <問題,…> <腕,…> <出力 jsonl> [段の計時 0/1]
腕: b 既定、x = XB_FAST、e = ELIM_SEARCH、xe = 両方。1T・直列。回ごとに腕の順を逆にする。計測中の印を置く"""
import atexit, json, os, re, signal, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent; R = D.parents[1]; V, L, TL, N, P, A, O = sys.argv[1:8]; PROF = len(sys.argv) > 8 and sys.argv[8] == "1"
M = R / ".git/measuring"
if M.exists(): sys.exit("ほかの計測中")
M.write_text(f"pid {os.getpid()}\nwhat rootlp5 xbab\n"); atexit.register(lambda: M.unlink(missing_ok=True)); signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
base = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")} | dict(OPENBLAS_NUM_THREADS="1", PYTHONPATH=V + "/python")
E = {"b": {}, "x": {"ENOMOTO_T_XB_FAST": "1"}, "e": {"ENOMOTO_LU_ELIM_SEARCH": "1"}}; E["xe"] = E["x"] | E["e"]
for n in range(int(N)):
    for p in P.split(","):
        arms = A.split(","); arms = arms[::-1] if n % 2 else arms
        for a in arms:
            e = base | E[a] | (dict(ENOMOTO_PROF_PHASES_EXT="1", ENOMOTO_DEBUG_EXT_ITERS="1") if PROF else {})
            r = subprocess.run([sys.executable, str(R / "analysis/rootlp_20261224/lpours.py"), f"{L}/{p}.mps", TL, "simplex"], env=e, cwd=V, capture_output=True, text=True, errors="replace")
            j = [json.loads(l) for l in r.stdout.split("\n") if l.startswith('{"status')]; d = dict(p=p, arm=a, rep=n, prof=PROF, rc=r.returncode) | (j[-1] if j else {})
            if PROF:
                t = r.stdout + r.stderr; d["us"] = {k: float(v) for k, v in re.findall(r"^  (\S+) +[\d.]+ms +[\d.]+% of wall +([\d.]+)us/iter", t, re.M)}; m = re.search(r"main_loop_iters=(\d+)", t); d["loop"] = int(m[1]) if m else None; m = re.search(r"refactor_count=(\d+)", t); d["refac"] = int(m[1]) if m else None
            open(O, "a").write(json.dumps(d) + "\n"); print(p, a, n, d.get("secs"), d.get("iters"), d.get("obj"), d.get("loop"), d.get("refac"), {k: d["us"].get(k) for k in ("xb_update", "refactor", "ftran")} if PROF else "", flush=True)
