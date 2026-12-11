"""段 5 の計測 (HEAD5 の依頼、2026-12-08): python analysis/linlearn_20261207/run5.py <出力> <問題,...|lcgproof|p58> <スレッド数> [種...] [tl=秒] [-- 腕...]
p58 は analysis/cbcimpl_20261029/probs.py の 58 問。上限は既定 300 秒で、tl= で変える。腕 def (既定のまま) と L0 (既定 + LINLEARN 1cdrg、PRELCG なし) は P58 の計測用。
run4.py の写しで、問題・出力・腕を引数で選ぶ (lcgproof は analysis/lcgproof_20261207/picked.json の 19 問)。LINLEARN_EXT の行も残す。
以下は run4.py の説明:
木を開く純整数 (またはほぼ純整数) の 12 問 × 腕 (A・A_d・A_dr) を、上限 300 秒で順に解く。→ res4.jsonl に 1 行ずつ足す (途中から再開できる)。
暫定解の履歴 (診断 `ENOMOTO_MIP_TRACE_INC`、道筋は変えない) を残し、証明の時間 (最後の改善から終わりまで) を出せるようにする。
問題の選び方は README の 13 節 (rel240b・rel240c・stuck240・lcgproof の既定 1T で 10〜300 秒・ノード 1000 以上、連続の列が 16% 以下)。"""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path
D = Path(__file__).resolve().parent; WT = D.parents[1]
args = sys.argv[1:]
OUT = Path(args.pop(0)).resolve()
_pp = args.pop(0)
if _pp == "p58":
    sys.path.insert(0, str(WT / "analysis/cbcimpl_20261029"))
    import probs as _p58  # noqa: E402
    PROBS = list(_p58.PROBS)
else:
    PROBS = ([p["problem"] for p in json.load(open(WT / "analysis/lcgproof_20261207/picked.json"))["picked"]] if _pp == "lcgproof" else _pp.split(","))
ARMS = {
    "def": {},
    # 試作 ENOMOTO_MIP_LINPRE (README 23 節〜) と、比べる係数の締め (PROBE_STRENGTHEN・IMPLAGG。どれも既定は切)
    "A_lp": {"ENOMOTO_MIP_PRELCG": "A", "ENOMOTO_MIP_LINPRE": "1"},
    "A_lpa": {"ENOMOTO_MIP_PRELCG": "A", "ENOMOTO_MIP_LINPRE": "a"},
    "A_ps": {"ENOMOTO_MIP_PRELCG": "A", "ENOMOTO_MIP_PROBE_STRENGTHEN": "1"},
    "A_ia": {"ENOMOTO_MIP_PRELCG": "A", "ENOMOTO_MIP_IMPLAGG": "1"},
    "A_all": {"ENOMOTO_MIP_PRELCG": "A", "ENOMOTO_MIP_LINPRE": "1", "ENOMOTO_MIP_PROBE_STRENGTHEN": "1", "ENOMOTO_MIP_IMPLAGG": "1"},
    # 前処理の LCG のポートフォリオ型 (PRELCG の N、analysis/prelcgn_20261209) と基準 (A・AP)
    "AN": {"ENOMOTO_MIP_PRELCG": "AN"},
    "AP": {"ENOMOTO_MIP_PRELCG": "AP"},
    "APN": {"ENOMOTO_MIP_PRELCG": "APN"},
    # PROBE_STRENGTHEN と IMPLAGG を一緒に立てると、LINPRE によらず bnatt500・net12 が誤って実行不能になる (README 24 節)。そのため組は片方ずつ
    "A_lpps": {"ENOMOTO_MIP_PRELCG": "A", "ENOMOTO_MIP_LINPRE": "1", "ENOMOTO_MIP_PROBE_STRENGTHEN": "1"},
    "A_lpia": {"ENOMOTO_MIP_PRELCG": "A", "ENOMOTO_MIP_LINPRE": "1", "ENOMOTO_MIP_IMPLAGG": "1"},
    "L0": {"ENOMOTO_MIP_LINLEARN": "1cdrg"},
    "A": {"ENOMOTO_MIP_PRELCG": "A"},
    "A_d": {"ENOMOTO_MIP_PRELCG": "A", "ENOMOTO_MIP_LINLEARN": "1cd"},
    "A_dr": {"ENOMOTO_MIP_PRELCG": "A", "ENOMOTO_MIP_LINLEARN": "1cdr"},
    "A_dg": {"ENOMOTO_MIP_PRELCG": "A", "ENOMOTO_MIP_LINLEARN": "1cdg"},
    "A_drg": {"ENOMOTO_MIP_PRELCG": "A", "ENOMOTO_MIP_LINLEARN": "1cdrg"},
    "R": {"ENOMOTO_MIP_PRELCG": "A", "ENOMOTO_MIP_RCROW": "1"},
    "L": {"ENOMOTO_MIP_PRELCG": "A", "ENOMOTO_MIP_LINLEARN": "1cdrg"},
    "RL": {"ENOMOTO_MIP_PRELCG": "A", "ENOMOTO_MIP_RCROW": "1", "ENOMOTO_MIP_LINLEARN": "1cdrg"},
}
TL = 300
LOG = False
for a in list(args):
    if a.startswith("tl="): TL = int(a[3:]); args.remove(a)
    if a == "log": LOG = True; args.remove(a)  # ENOMOTO_MIP_LOG=1 (PROBE_STRENGTHEN・IMPLAGG の数えを取る。秒の比べには使わない)
arms = ["A", "R", "L", "RL"]
if "--" in args:
    i = args.index("--"); arms = args[i + 1:]; args = args[:i]
threads = int(args[0]); seeds = [int(s) for s in args[1:]] or [1, 2]
done = {(r["prob"], r["arm"], r["threads"], r["seed"]) for r in map(json.loads, OUT.read_text().splitlines())} if OUT.exists() else set()
CPU = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), "?")
commit = subprocess.run(["git", "rev-parse", "--short=9", "HEAD"], cwd=WT, capture_output=True, text=True).stdout.strip()
KEYS = ["tried", "obj", "learned", "fallback", "start", "conflicts", "tightened", "used_rows", "removed", "dup", "live", "checks", "idle", "skip"]
for prob in PROBS:
    for seed in seeds:
        for arm in arms:
            if (prob, arm, threads, seed) in done: continue
            env = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
            env.update({"ENOMOTO_MIP_THREADS": str(threads), "ENOMOTO_T_MIP_SEED": str(seed), "ENOMOTO_MIP_TRACE_INC": "1", **ARMS[arm]})
            if LOG: env["ENOMOTO_MIP_LOG"] = "1"
            with tempfile.TemporaryFile("w+") as ef:  # 標準エラーはファイルへ (パイプが詰まらないように)
                pr = subprocess.run([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(WT / f".miplib_cache/{prob}.mps"), "--time-limit", str(TL), "--threads", str(threads)],
                                    cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True, timeout=TL * 3 + 300)
                ef.seek(0); err = ef.read().splitlines()
            try: res = json.loads([l for l in pr.stdout.splitlines() if l.startswith("{")][-1])
            except Exception: res = {"status": "crash"}  # noqa: BLE001
            res.pop("trace", None)
            res["trace"] = [[float(t), float(z)] for _, t, z in (l.split() for l in err if l.startswith("MIP-INC ") and len(l.split()) == 3)]
            ll = dict.fromkeys(KEYS, 0); nl = 0
            for line in err:
                if line.startswith("LINLEARN: "):
                    nl += 1
                    for k, v in zip(KEYS, [int(x) for x in re.findall(r"-?\d+", line)]): ll[k] += v
            ll["engines"] = nl
            l2 = {}
            for line in err:
                if line.startswith("LINLEARN2: "):
                    t = line.split()[1:]
                    for k, v in zip(t[0::2], t[1::2]): l2[k] = l2.get(k, 0) + int(v)
            if l2: ll["s2"] = l2
            ext = [l for l in err if l.startswith("LINLEARN_EXT")]
            if ext: ll["ext"] = ext
            # LINPRE の数え (最後の行が全体)、PROBE_STRENGTHEN が置き換えた行・IMPLAGG が締めた係数 (前処理のかけ直しごとの和)
            lp = [l for l in err if l.startswith("LINPRE pre:") or l.startswith("LINPRE root:")]
            if lp: ll["linpre"] = dict(zip(lp[-1].split()[2::2], map(int, lp[-1].split()[3::2])))
            ll["ps_rows"] = sum(int(m.group(1)) for m in (re.search(r"strengthened (\d+) rows \(PROBE_STRENGTHEN\)", l) for l in err) if m)
            ll["ia_coefs"] = sum(int(m.group(1)) for m in (re.search(r"IMPLAGG: (\d+) coefficients", l) for l in err) if m)
            ll["linpre_bad"] = [l for l in err if l.startswith("LINPRE: not stashed")][:3]
            pn = [l for l in err if l.startswith("PRELCG_N:")]
            if pn: ll["prelcg_n"] = dict(zip(pn[-1].split()[1::2], pn[-1].split()[2::2]))
            with open(OUT, "a") as f:
                f.write(json.dumps({"prob": prob, "arm": arm, "threads": threads, "seed": seed, "env": ARMS[arm], "result": res, "linlearn": ll, "commit": commit, "cpu": CPU, "tl": TL}) + "\n")
            q = res; print(prob, arm, threads, seed, q.get("status"), q.get("time"), q.get("nodes"), ll["conflicts"], ll["used_rows"], flush=True)
