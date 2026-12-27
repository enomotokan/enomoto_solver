"""作業表を直列に、組 (2 行) ごとに回し、指定の分がたったら切り上げる: python3 serial.py <作業木> <分> <作業表> <出力> [<作業表> <出力> …]。続きから回る。全部済めば ALLDONE を出す。"""
import json, os, subprocess, sys, tempfile, time
wt, mins = sys.argv[1], float(sys.argv[2]); t0 = time.time(); here = os.path.dirname(os.path.abspath(__file__)); left = 0
for jf, out in zip(sys.argv[3::2], sys.argv[4::2]):
    J = json.load(open(jf))
    for i in range(0, len(J), 2):
        done = {(r["tag"], r["problem"], r["th"], r["seed"]) for r in map(json.loads, open(out))} if os.path.exists(out) else set()
        if all((x[4], x[0], x[3], x[1]) in done for x in J[i:i + 2]): continue
        if time.time() - t0 > mins * 60: left += 2; continue
        with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
            json.dump(J[i:i + 2], f); f.flush(); subprocess.run([sys.executable, here + "/../lpperiter_20261225/pairs.py", f.name, out, wt, "1"], stdout=subprocess.DEVNULL)
print("ALLDONE" if left == 0 else f"残り {left} 行")
