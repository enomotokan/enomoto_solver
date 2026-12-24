"""HiGHS 1.16.1 (印つき、highs_path.patch) の最初の根の分離の 1〜5 ラウンドの LP の値: python3 hroot.py <highs の実行ファイル> <出力.jsonl> <問題,...> [種,...]
腕: path (パスだけ)・all。SEPCNT の行の obj は、そのラウンドで分離する前の LP の値 (元の目的)。サブ MIP の行は印の側で出さない。"""
import json, os, re, subprocess, sys
from pathlib import Path
B, OUT = sys.argv[1], Path(sys.argv[2]); P = sys.argv[3].split(","); S = [int(x) for x in (sys.argv[4] if len(sys.argv) > 4 else "1").split(",")]
WT = Path(__file__).resolve().parents[2]
done = {(r["tag"], r["p"], r["seed"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
for p in P:
    for s in S:
        for tag, off in (("path", "impl,clique,tab,modk,msched"), ("all", "")):
            if (tag, p, s) in done: continue
            of = OUT.with_suffix(f".{p}.opt"); of.write_text(f"threads = 1\nmip_max_nodes = 1\nmip_rel_gap = 0\nrandom_seed = {s}\n")
            env = dict(os.environ, HIGHS_SEP_LOG="1", OPENBLAS_NUM_THREADS="1"); 
            if off: env["HIGHS_SEP_OFF"] = off
            pr = subprocess.Popen([B, "--options_file", str(of), "--time_limit", "100", str(WT / ".miplib_cache" / f"{p}.mps")], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, text=True, errors="replace")
            v, k = [], []
            for l in pr.stdout:
                if m := re.match(r"SEPCNT obj (\S+) .* path (\d+) .* selected (\d+)", l):
                    v.append(float(m[1])); k.append([int(m[2]), int(m[3])])
                    if len(v) == 6: pr.kill(); break
            pr.wait(); of.unlink()
            r = dict(tag=tag, p=p, seed=s, obj=v, cuts=k)
            with open(OUT, "a") as h: h.write(json.dumps(r) + "\n")
            print(tag, p, s, [f"{x:.6g}" for x in v], k[:5], flush=True)
