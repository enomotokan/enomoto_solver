"""12 節の診断: 最後の研磨の時間の内訳。python diag12.py → logs/diag12_*.log (コミットしない) と diag12.txt (研磨の行だけ)。
dano3_5・snp-02-004-104 × 1・4 スレッド × 上限 120 秒 × {A (POLISH_PRESOLVE=1 + OVERRUN240=p), def (既定の温めた研磨)}、種 1。
診断の環境変数: POLISH_STATS=vrt (t = 前処理つきの経路の節目、r = 温めた研磨の反復と同時実行の記録)、XOLAZY_LOG (同時実行の記録)、
DEBUG_RACE (G5SEQ・同時実行の行)、DEBUG_CROSSOVER (クロスオーバーの行)。"""
import os, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
(D / "logs").mkdir(exist_ok=True)
DG = {"ENOMOTO_MIP_POLISH_STATS": "vrt", "ENOMOTO_MIP_XOLAZY_LOG": "1", "ENOMOTO_DEBUG_RACE": "1", "ENOMOTO_DEBUG_CROSSOVER": "1"}
CFGS = {"A": {"ENOMOTO_MIP_POLISH_PRESOLVE": "1", "ENOMOTO_MIP_OVERRUN240": "p"}, "def": {}}
out = open(D / "diag12.txt", "a")
for p in ["dano3_5", "snp-02-004-104"]:
    for th in (1, 4):
        for c, ev in CFGS.items():
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update({"ENOMOTO_MIP_THREADS": str(th), "ENOMOTO_T_MIP_SEED": "1", **DG, **ev})
            log = D / "logs" / f"diag12_{p}_{c}_t{th}.log"
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / ".miplib_cache" / f"{p}.mps"), "--time-limit", "120", "--threads", str(th)],
                                cwd=WT, env=env, capture_output=True, text=True, timeout=600)
            log.write_text(pr.stderr + "\n" + pr.stdout)
            res = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            # 最後の研磨の場面 (final polish の行) から後の診断の行
            lines = pr.stderr.splitlines()
            k = max((i for i, l in enumerate(lines) if "final polish from the basis" in l), default=0)
            keep = [l for l in lines[k:] if any(s in l for s in ("POLISH", "G5SEQ", "race", "RACE", "crossover", "Crossover", "IPM", "ipm", "XO"))]
            out.write(f"== {p} {c} {th}T: {res[-1] if res else 'no result'}\n" + "\n".join(l[:400] for l in keep[:40]) + "\n")
            out.flush()
            print(p, c, th, res[-1][:150] if res else "none", flush=True)
