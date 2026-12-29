"""試作 ENOMOTO_MIP_RLT の比べ: python3 ab.py 出力.jsonl 秒 スレッド,... 並べ替え,... 値 問題...
問題・スレッド・並べ替えごとに、既定 (RLT=0) と試作 (RLT=値) を交互に直列で回し、1 行ずつ足す (あるものは飛ばす)。どちらも ENOMOTO_MIP_REORDER=0・種 1・ギャップ 1e-4。
並べ替え 0 は元のファイル、q > 0 は frac_20261226/permute_mps.py の q 番。ログは 出力の名前と同じ置き場 (logs_*) に要る行だけ残す。"""
import json, os, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
out, tl, ths, perms, val, *names = sys.argv[1:]; O = D / out; LG = D / ("logs_" + O.stem); LG.mkdir(exist_ok=True)
done = {(r["problem"], r["th"], r["perm"], r["arm"]) for r in map(json.loads, O.read_text().splitlines())} if O.exists() else set()
KEEP = re.compile(r"^(MIP: RLT:|SEPLEARN root .* root rlt|SEPLEARN root .* root: |CUTSTOP|MIP: cut loop done|MIP: root LP |MIP: IBYLD (?!h|round)|\{|MIP: restart|MIP: background cuts)|panicked|incumbent")
def mps(n, q):
    src = WT / ".miplib_cache" / f"{n}.mps"
    if q == 0: return src
    f = WT / ".miplib_cache/perm" / f"{n}__q{q}.mps"; f.parent.mkdir(exist_ok=True)
    if not f.exists(): subprocess.run([sys.executable, "-I", str(D.parent / "frac_20261226/permute_mps.py"), str(src), str(f), str(q)], check=True)
    return f
B0 = os.environ.get("AB_BASE", "0")  # 比べる元の腕 (既定は RLT を切ったもの)
i = 0
for n in names:
    for q in map(int, perms.split(",")):
        for th in ths.split(","):
            i += 1
            for arm in ((B0, val) if i % 2 else (val, B0)):
                if (n, int(th), q, arm) in done: continue
                env = dict(os.environ, PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED="1", ENOMOTO_MIP_LOG="1", ENOMOTO_MIP_CUTSTOP_LOG="1", ENOMOTO_MIP_REORDER="0", ENOMOTO_MIP_RLT=arm)
                s = subprocess.run([sys.executable, str(D.parent / "rel240g_20261228/worker.py"), "ours", str(mps(n, q)), tl, th, "1e-4"], cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace").stdout
                (LG / f"{n}__{th}T_q{q}_{arm}.txt").write_text("".join(l[:400] + "\n" for l in s.splitlines() if KEEP.search(l)))
                L = [l for l in s.splitlines() if l.startswith("{\"status\"")]
                r = dict(problem=n, th=int(th), perm=q, arm=arm, tl=float(tl), **(json.loads(L[-1]) if L else dict(status="crash")))
                with O.open("a") as f: f.write(json.dumps(r) + "\n")
                print(n, f"{th}T q{q} RLT={arm}", r["status"], round(r.get("time") or -1, 1), r.get("objective"), r.get("bound"), r.get("nodes"), flush=True)
