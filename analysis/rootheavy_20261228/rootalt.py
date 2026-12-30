"""根の LP の交代 (ENOMOTO_MIP_G5SEQ_CONT) の腕を、整数の問題の根の LP が終わるところまで (それで止める) 1T で比べる: python3 rootalt.py <出力.jsonl> <python/ の写し> <秒> <腕,…> 問題…
腕: def = 今の既定、q = 反復の上限の後に内点法と交互、qt = 内点法の手間の見込みで始めて交互 (+ LB2)、qtx = qt で大きさの線 5 万も外す。名前の後の @full は止めずに最後まで解く (res = 状態・秒・目的値・下界・ギャップ・ノード)"""
import json, os, re, subprocess, sys, time
from pathlib import Path
R = Path(__file__).resolve().parents[2]; out, PY, TL, AR = sys.argv[1:5]; AR = AR.split(",")
C = 'import sys, time, enomoto_solver as e\nM = e.Model(); M.readModel(sys.argv[1]); t = time.time(); s = M.solve(threads=1, time_limit=float(sys.argv[2]), log=False); print("RES", s.status, round(time.time() - t, 2), repr(s.objective), repr(s.best_bound), repr(s.mip_gap), s.nodes, file=sys.stderr, flush=True)'
E = {"def": {}, "q": {"ENOMOTO_MIP_G5SEQ_CONT": "q"}, "qt": {"ENOMOTO_MIP_G5SEQ_CONT": "qt", "ENOMOTO_IPM_NORMAL_LB2": "1"}}
E["qtx"] = dict(E["qt"], ENOMOTO_T_MIP_G5SEQ_SIZE="0")
E["t"] = dict(E["qt"], ENOMOTO_MIP_G5SEQ_CONT="t")
B = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}; B.update(OPENBLAS_NUM_THREADS="1", PYTHONPATH=PY, ENOMOTO_MIP_LOG="1", ENOMOTO_DEBUG_RACE="1"); SRC = (Path(PY) / "HEAD").read_text().strip()
done = {(r["p"], r["arm"]) for r in map(json.loads, open(out))} if Path(out).exists() else set()
for i, p in enumerate(sys.argv[5:]):
    k = i % len(AR)
    for a in AR[k:] + AR[:k]:
        if (p, a) in done: continue
        n, full = a.split("@")[0], a.endswith("@full"); q = subprocess.Popen([sys.executable, "-c", C, str(Path(os.environ.get("ROOTALT_DIR", R / ".miplib_cache")) / f"{p}.mps"), TL], env=dict(B, **E[n]), stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True, errors="replace")
        r = dict(p=p, arm=a, tl=TL, src=SRC, root=None, res=None, L=[]); t0 = time.time()
        for l in q.stderr:
            if "G5SEQ" in l and len(r["L"]) < 80: r["L"].append(l.strip()[:300])
            if (m := re.search(r"solving the root LP \((\S+)s\)", l)) and "t0" not in r: r["t0"] = float(m[1])
            if (m := re.match(r"MIP: root LP (\S+) \((\d+) iters, (\S+)s\)", l)) and r["root"] is None:
                r["root"], r["it"], r["t1"] = m[1], int(m[2]), float(m[3])
            if (m := re.search(r"root LP work: (\S+) tick-s \(\d+ iters, (\S+)s\)", l)) and "sec" not in r:
                r["sec"] = float(m[2])
                if not full: q.kill(); break
            if (m := re.match(r"RES (\S+) (\S+) (\S+) (\S+) (\S+) (\S+)", l)): r["res"] = [m[1], float(m[2]), *m.groups()[2:]]
        q.stderr.close(); q.wait(); r["wall"] = round(time.time() - t0, 1)
        open(out, "a").write(json.dumps(r, ensure_ascii=False) + "\n"); print(p, a, r.get("t0"), r.get("sec"), r["root"], r.get("it"), r["res"], flush=True)
