#!/usr/bin/env python3
"""PRELCG の P を外して含意を戻した腕の効き目 (nodesep 5.20 節、HEAD5 の依頼)。

使い方: python3 arm.py out.jsonl 問題,... 腕,... 種,... 秒 [スレッド数]
- 腕: def (既定) / np (ENOMOTO_MIP_PRELCG=AQJUK: P を外し、プロービングを前の形に。含意が戻る) /
  npvb (np + ENOMOTO_MIP_VB_IMPL=1: 含意を連続列の可変上下界にも使う) /
  fn (ENOMOTO_MIP_PRBSIMPLE=fn: P のまま、LCG のプロービングで連続列の変化を記録する。既定の fcn から c を外す) / fnvb (fn + VB_IMPL=1) /
  pi (ENOMOTO_MIP_PRBIMPL=1: 既定の fcn のまま、連続列の変化を片側の含意にだけ残す試作) / pivb (pi + VB_IMPL=1) /
  fnsel (fn + ENOMOTO_MIP_IMPLBD_SELECT=1: implied bound カットも選びを通す) /
  fn2・fn3・fn23 (fn + 試作 ENOMOTO_MIP_IBYLD=s・r・sr: implbd の採り方を成果で決める、5.20 節の設計の 2・3) /
  fnq・fnqr (fn + IBYLD=q・qr: implbd に前のラウンドで張り付いた本数の枠を付ける) /
  fnh (fn + IBYLD=h: implbd を HiGHS 流の選び (平行度 0.1) で implbd の中だけで絞る) /
  fnhc (fn + IBYLD=hc: h の選びを相手が連続列の implbd だけに掛ける) /
  pihc (PRBIMPL=1 + IBYLD=hc: 前処理は既定のまま、連続列への含意だけ足して hc で選ぶ)。
- どの腕も診断 ENOMOTO_MIP_DEBUG_SEPPROF (根の分離器ごとの候補・採った数) と ENOMOTO_MIP_DEBUG_PROBE_IMPLIED (含意の数) を付ける
  (出すだけ。SEPPROF は時刻を読むので秒にわずかに効く。3 腕とも同じ)。
- 1T、ENOMOTO_MIP_LOG=1、開始解・打ち切り値なし。ログ全体を logs/arm/ に gz で残す。
"""
import gzip
import json
import os
import re
import subprocess
import sys
from pathlib import Path

D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402

OUT = Path(sys.argv[1])
PROBS = sys.argv[2].split(",")
ARMS = sys.argv[3].split(",")
SEEDS = [int(s) for s in sys.argv[4].split(",")]
TL = int(sys.argv[5])
# 6 番目の引数 (任意): スレッド数 (既定 1)。1 でないときは腕の名前に `_t<スレッド数>` を付けて記録する
TH = int(sys.argv[6]) if len(sys.argv) > 6 else 1
# 環境変数 ARM_LOG (任意): ログの置き場 (この台本のある場所からの相対。既定 logs/arm。台ごとに分けるとき)
LOG = D / os.environ.get("ARM_LOG", "logs/arm")
LOG.mkdir(parents=True, exist_ok=True)
commit = subprocess.run(["git", "-C", str(WT), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True).stdout.strip()
done = {(r["problem"], r["arm"], r["seed"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
ENV = {"def": {}, "np": {"ENOMOTO_MIP_PRELCG": "AQJUK"}, "npvb": {"ENOMOTO_MIP_PRELCG": "AQJUK", "ENOMOTO_MIP_VB_IMPL": "1"},
       "fn": {"ENOMOTO_MIP_PRBSIMPLE": "fn"}, "fnvb": {"ENOMOTO_MIP_PRBSIMPLE": "fn", "ENOMOTO_MIP_VB_IMPL": "1"},
       "pi": {"ENOMOTO_MIP_PRBIMPL": "1"}, "fnsel": {"ENOMOTO_MIP_PRBSIMPLE": "fn", "ENOMOTO_MIP_IMPLBD_SELECT": "1"},
       "fn2": {"ENOMOTO_MIP_PRBSIMPLE": "fn", "ENOMOTO_MIP_IBYLD": "s"}, "fn3": {"ENOMOTO_MIP_PRBSIMPLE": "fn", "ENOMOTO_MIP_IBYLD": "r"},
       "fn23": {"ENOMOTO_MIP_PRBSIMPLE": "fn", "ENOMOTO_MIP_IBYLD": "sr"},
       "fnq": {"ENOMOTO_MIP_PRBSIMPLE": "fn", "ENOMOTO_MIP_IBYLD": "q"}, "fnh": {"ENOMOTO_MIP_PRBSIMPLE": "fn", "ENOMOTO_MIP_IBYLD": "h"}, "fnhc": {"ENOMOTO_MIP_PRBSIMPLE": "fn", "ENOMOTO_MIP_IBYLD": "hc"}, "pihc": {"ENOMOTO_MIP_PRBIMPL": "1", "ENOMOTO_MIP_IBYLD": "hc"},
       # 2026-12-23 の fnhc の既定化の後 (既定 = fnhc): old = 前の既定 (PRBSIMPLE=fcn・IBYLD=0)、*5 = FMjE の ENOMOTO_T_DUAL_RANGE_CHECK=5 を足す
       "old": {"ENOMOTO_MIP_PRBSIMPLE": "fcn", "ENOMOTO_MIP_IBYLD": "0"}, "def5": {"ENOMOTO_T_DUAL_RANGE_CHECK": "5"},
       "old5": {"ENOMOTO_MIP_PRBSIMPLE": "fcn", "ENOMOTO_MIP_IBYLD": "0", "ENOMOTO_T_DUAL_RANGE_CHECK": "5"},
       # 診断 (roll3000): subfcn = サブ MIP の前処理だけ PRBSIMPLE=fcn、submemo = サブ MIP の前処理は列挙の記憶を別に持つ
       "subfcn": {"ENOMOTO_MIP_PRBSIMPLE_SUB": "fcn"}, "submemo": {"ENOMOTO_MIP_SUBMEMO": "sep"},
       # 分枝の値の天井の候補 4 (SWEEP-BRANCH から引き取り、HEAD5 の依頼 2026-12-23): 衝突の重みの立ち上がりの真ん中 CW_RAMP_MID 0.69 の半分・2 倍
       "cwh": {"ENOMOTO_T_MIP_CW_RAMP_MID": "0.345"}, "cwd": {"ENOMOTO_T_MIP_CW_RAMP_MID": "1.38"}, "fnqr": {"ENOMOTO_MIP_PRBSIMPLE": "fn", "ENOMOTO_MIP_IBYLD": "qr"}, "pivb": {"ENOMOTO_MIP_PRBIMPL": "1", "ENOMOTO_MIP_VB_IMPL": "1"}}


def parse(err):
    d = {}
    m = re.findall(r"SEPPROF restarts (\d+) rounds (\d+) \(ms/round\)", err)
    cc = re.findall(r"SEPPROF restarts \d+   cands/chosen per round:(.*)", err)
    # 最初の SEPPROF の塊 (外側の根) を使う
    if m and cc:
        rounds = int(m[0][1])
        d["root_rounds"] = rounds
        for name, c, h in re.findall(r" (\w+) ([\d.]+)/([\d.]+) \(face", cc[0]):
            d[f"root_{name}"] = [round(float(c) * rounds), round(float(h) * rounds)]
    ib = re.findall(r"(\d+) implied bounds kept", err) or re.findall(r"(\d+) implied bounds \(", err)
    d["implied"] = int(ib[0]) if ib else None
    pre = re.findall(r"MIP: solving the root LP \(([\d.]+)s\)", err)
    d["pre_secs"] = float(pre[0]) if pre else None
    yl = re.findall(r"MIP: IBYLD: tight/added by family:(.*)", err)
    d["ibyld"] = yl[-1].strip() if yl else None
    hs = re.findall(r"MIP: IBYLD h: selected (\d+) of (\d+) implied bound candidates \([^)]*\), kept (\d+) others", err)
    d["ibyld_h"] = [sum(int(t[0]) for t in hs), sum(int(t[1]) for t in hs), sum(int(t[2]) for t in hs)] if hs else None
    vb = re.findall(r"VB_IMPL: (\d+) variable bounds", err)
    d["vb_impl"] = int(vb[0]) if vb else None
    return d


for p in PROBS:
    mps = WT / ".miplib_cache" / f"{p}.mps"
    if not mps.exists():
        mps = rb.fetch(p, WT / ".miplib_cache")
    for s in SEEDS:
        for a0 in ARMS:
            a = a0 if TH == 1 else f"{a0}_t{TH}"
            if (p, a, s) in done:
                continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update(PYTHONPATH=str(WT / "python"), OPENBLAS_NUM_THREADS="1", ENOMOTO_T_MIP_SEED=str(s), ENOMOTO_MIP_LOG="1",
                       ENOMOTO_MIP_DEBUG_SEPPROF="1", ENOMOTO_MIP_DEBUG_PROBE_IMPLIED="1", **ENV[a])
            pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps),
                                 "--time-limit", str(TL), "--threads", str(TH)], cwd="/", env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)
            js = [l for l in pr.stdout.splitlines() if l.startswith("{")]
            res = json.loads(js[-1]) if js else {"status": "crash", "returncode": pr.returncode, "err": pr.stderr[-400:]}
            res.pop("x", None)
            res.pop("trace", None)
            rec = {"problem": p, "arm": a, "seed": s, "tl": TL, "commit": commit, "result": res, "diag": parse(pr.stderr)}
            with gzip.open(LOG / f"{p}_{a}_s{s}.log.gz", "wt") as f:
                f.write(pr.stderr)
            with open(OUT, "a") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(p, a, s, res.get("status"), res.get("time"), res.get("nodes"), res.get("root_bound"), json.dumps(rec["diag"]), flush=True)
print("ALLDONE")
