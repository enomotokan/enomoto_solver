"""解ける問題の繰り返しの計測: python3 rep.py <版> <回数> [スレッド]。1 本ずつ、既定と pge を交互に (先後は回ごとに入れ替え)。
台の速さのぶれを割り引くため、同じ手間のはずの 1 回目のプロービングの秒 (P1) も並べる。札は def#回・pge#回、結果は res.jsonl"""
import gzip, re, subprocess, sys
from pathlib import Path
D = Path(__file__).resolve().parent; V, N = sys.argv[1], int(sys.argv[2]); T = sys.argv[3] if len(sys.argv) > 3 else "1"
PS = [p + q for p in ("neos-4722843-widden", "app1-1") for q in ("", "__q1", "__q2")] + ["piperout-08", "gfd-schedulen180f7d50m30k18", "gfd-schedulen180f7d50m30k18__q2"]
for i in range(N):
    for p in PS:
        for a in (["def", "pge"] if i % 2 == 0 else ["pge", "def"]):
            o = subprocess.run([sys.executable, str(D / "run.py"), V, p, T, "1", "300", "ours", f"{a}#{i}", f"ENOMOTO_MIP_PREGD={'pg' if a == 'def' else 'pge'}"], capture_output=True, text=True).stdout.strip()
            f = D / "logs" / f"{a}#{i}_{p}_t{T}_s1.log.gz"; m = re.search(r"P: probing by the LCG engine.*?\((\d+\.\d+)s, ticks", gzip.open(f, "rt").read()) if f.exists() else None
            print(o, "P1", m and m[1], flush=True)
