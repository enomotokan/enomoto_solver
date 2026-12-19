"""DOMCOL_ALL (10% の判定をやめる) と、MCF の網を守る直しの前後比べ。README の 7 節。
腕: def (既定)、all (`ENOMOTO_MIP_DOMCOL_ALL=1`)、rn (`=rn`: 網の流量の列を固定から外す)、rnp (`=rnp`: そのうえ根で網があった問題では再スタートで固定しない、後から足した腕)、detach (`=1` と `ENOMOTO_MIP_MCFDETACH=1`)。
問題: `=rn` で固定が変わる 3 問 (nu25-pr12・nu120-pr12・fiber。ほかの 28 問は網がないか固定が 0 で、rn は all と同じ。screen_n.txt)。
{1T, 4T} × 種 1〜8 × 60 秒。結果は 1 行ずつ res_mcfdom.jsonl に追記し、済んだ組は飛ばす (2 時間の上限で止まったら同じコマンドで続ける)。

使い方 (リポジトリの根で): python analysis/cpsatpre_20261202/mcfdom.py [carry]
  `carry` なら README の 8 節の比べ (根の網を再スタートの後へ持ち越す `ENOMOTO_MIP_MCFCARRY`)。nu25-pr12・nu120-pr12 × 4T × 種 1〜8、
  腕 def・carry・rn・rncarry、結果は res_mcfcarry.jsonl。ログ (`ENOMOTO_MIP_LOG`) から根と再スタート後の mcf の伸びと MCFCARRY の行を残す。
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
OUT = HERE / "res_mcfdom.jsonl"
ARMS = {
    "def": {},
    "all": {"ENOMOTO_MIP_DOMCOL_ALL": "1"},
    "rn": {"ENOMOTO_MIP_DOMCOL_ALL": "rn"},
    "detach": {"ENOMOTO_MIP_DOMCOL_ALL": "1", "ENOMOTO_MIP_MCFDETACH": "1"},
    "rnp": {"ENOMOTO_MIP_DOMCOL_ALL": "rnp"},
}
PROBS = ["nu25-pr12", "fiber", "nu120-pr12"]
THREADS = [1, 4]
SEEDS = range(1, 9)
TL = 60
GAIN = re.compile(r"SEPLEARN root restarts 0 root mcf .* gain (\S+)")
GAINR = re.compile(r"SEPLEARN root restarts ([1-9]) root mcf .* cands (\d+) .* gain (\S+)")
CARRY = {"def": {}, "carry": {"ENOMOTO_MIP_MCFCARRY": "1"}, "rn": {"ENOMOTO_MIP_DOMCOL_ALL": "rn"},
         "rncarry": {"ENOMOTO_MIP_DOMCOL_ALL": "rn", "ENOMOTO_MIP_MCFCARRY": "1"}}


def main():
    global OUT, ARMS, PROBS, THREADS
    carry = len(sys.argv) > 1 and sys.argv[1] == "carry"
    if carry:
        OUT, ARMS, PROBS, THREADS = HERE / "res_mcfcarry.jsonl", CARRY, ["nu25-pr12", "nu120-pr12"], [4]
    sys.path.insert(0, str(REPO / "scripts"))
    from run_miplib_benchmark import fetch
    done = set()
    if OUT.exists():
        for l in OUT.read_text().splitlines():
            if l.strip():
                r = json.loads(l)
                done.add((r["problem"], r["threads"], r["seed"], r["arm"]))
    for p in PROBS:
        mps = fetch(p, REPO / ".miplib_cache")
        for th in THREADS:
            for s in SEEDS:
                for arm, val in ARMS.items():
                    if (p, th, s, arm) in done:
                        continue
                    env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
                    env["ENOMOTO_MIP_SEPSTAT"] = "1"  # (ENOMOTO_MIP_LOG が無いので SEPLEARN の行は出ず、mcf_gain は常に None)
                    env["ENOMOTO_T_MIP_SEED"] = str(s)
                    if carry:
                        env["ENOMOTO_MIP_LOG"] = "1"
                    env.update(val)
                    w = time.time()
                    pr = subprocess.run([sys.executable, str(REPO / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps),
                                         "--time-limit", str(TL), "--threads", str(th)], env=env, capture_output=True, text=True)
                    res = None
                    for line in pr.stdout.splitlines():
                        if line.startswith("{"):
                            try:
                                res = json.loads(line)
                            except json.JSONDecodeError:
                                pass
                    g = [float(m.group(1)) for m in map(GAIN.search, pr.stderr.splitlines()) if m]
                    row = {"problem": p, "threads": th, "seed": s, "arm": arm, "tl": TL, "result": res, "mcf_gain": g[0] if g else None,
                           "rc": pr.returncode, "wall": round(time.time() - w, 1)}
                    if carry:
                        row["mcf_restart"] = [(int(m.group(1)), int(m.group(2)), float(m.group(3))) for m in map(GAINR.search, pr.stderr.splitlines()) if m]
                        row["carry_log"] = [l for l in pr.stderr.splitlines() if "MCFCARRY" in l][:3]
                    if res is None:
                        row["stderr_tail"] = pr.stderr[-2000:]
                    with OUT.open("a") as f:
                        f.write(json.dumps(row) + "\n")
                    print(p, th, s, arm, res and (res["status"], res["objective"], round(res["time"], 1)), row["mcf_gain"], flush=True)


if __name__ == "__main__":
    main()
