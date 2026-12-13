"""前処理の LCG (PRELCG) を既定にするかの判断材料 (HEAD5 の依頼 2026-12-09、analysis/regprobe_20261208/run.py の写し):
SCC_SRC=<コミット> python analysis/prelcgeff_20261209/run.py [設定,...] [スレッド数,...] [種,...] [上限秒 (既定 60)]
- 問題は P58 (analysis/cbcimpl_20261029/probs.py) と analysis/lcgproof_20261207/picked.json の 19 問を合わせた 69 問。(問題, スレッド数, 種) ごとに設定を続けて回す (同じ機械の同じころに並べるため)。結果は res.jsonl に 1 行ずつ足す。
- 止めても同じコマンドで続きから回る (同じ (問題, 設定, スレッド数, 種, 版) の行があれば飛ばす)。
- 1 回の求解は scripts/run_miplib_benchmark.py --worker-ours、上限 + 300 秒で打ち切り。stderr から次を結果に残す:
  診断 LCGPROOF の行と閉じた理由の行 (analysis/lcgproof_20261207/run.py の pick と同じ形、result.lcg)、LINLEARN_EXT の行 (result.ext)。
  暫定解の履歴は result.trace (ENOMOTO_MIP_TRACE_INC)。行の cfg は「設定_t スレッド数」(lcgproof の summ.py と同じ形)。ログは logs/ (コミットしない)。
- 前処理の秒は診断 ENOMOTO_MIP_DEBUG_PRETIME の `PRETIME total=` の行 (result.ext)。前処理の LCG の秒は `MIP: PRELCG summary` の行。
- 環境変数 RP_PROBS (問題名のカンマ区切り) で問題を絞る。RP_OUT で結果のファイル名を変える (既定 res.jsonl)。"""
import gzip, json, os, re, subprocess, sys, tempfile, time
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
sys.path.insert(0, str(WT / "scripts"))
import run_miplib_benchmark as rb  # noqa: E402

CFGS = {
    # 既定 (ENOMOTO_ の環境変数なし)
    "D": {},
    "A": {"ENOMOTO_MIP_PRELCG": "A"},
    "AJ": {"ENOMOTO_MIP_PRELCG": "AJ"},
    "APJ": {"ENOMOTO_MIP_PRELCG": "APJ"},
    "APQJ": {"ENOMOTO_MIP_PRELCG": "APQJ"},
    # U (analysis/prelcgeff_20261209): 回の長さの上限と成果 ÷ 手間の止め
    "AU": {"ENOMOTO_MIP_PRELCG": "AU"},
    "AJU": {"ENOMOTO_MIP_PRELCG": "AJU"},
    "APQJU": {"ENOMOTO_MIP_PRELCG": "APQJU"},
    # 仮説 2 の確かめ (木と並行の LCG スレッドを切る): 既定と APQJ
    "D0": {"ENOMOTO_MIP_LCGTHREAD": "0"},
    "APQJ0": {"ENOMOTO_MIP_PRELCG": "APQJ", "ENOMOTO_MIP_LCGTHREAD": "0"},
    # ROOTLCG (analysis/rootlcg_20261206、根でも全体の LCG) と K (lpprobe の後の回を根の LP の後へ)・RR2 me (根の再スタートの判定)
    "R": {"ENOMOTO_MIP_ROOTLCG": "l"},
    "Ro": {"ENOMOTO_MIP_ROOTLCG": "lo"},
    "APQJURo": {"ENOMOTO_MIP_PRELCG": "APQJU", "ENOMOTO_MIP_ROOTLCG": "lo"},
    "APQJUKRo": {"ENOMOTO_MIP_PRELCG": "APQJUK", "ENOMOTO_MIP_ROOTLCG": "lo"},
    "APQJUR": {"ENOMOTO_MIP_PRELCG": "APQJU", "ENOMOTO_MIP_ROOTLCG": "l"},
    "APQJUK": {"ENOMOTO_MIP_PRELCG": "APQJUK"},
    "APQJUKR": {"ENOMOTO_MIP_PRELCG": "APQJUK", "ENOMOTO_MIP_ROOTLCG": "l"},
    "APQJUKme": {"ENOMOTO_MIP_PRELCG": "APQJUK", "ENOMOTO_MIP_ROOTRESTART2": "me"},
    "APQJUKRome": {"ENOMOTO_MIP_PRELCG": "APQJUK", "ENOMOTO_MIP_ROOTLCG": "lo", "ENOMOTO_MIP_ROOTRESTART2": "me"},
    "APQJUKRme": {"ENOMOTO_MIP_PRELCG": "APQJUK", "ENOMOTO_MIP_ROOTLCG": "l", "ENOMOTO_MIP_ROOTRESTART2": "me"},
    # H7if のポートフォリオ型 (N、4T 以上で補助の探索役を並べる。1T・2T は N なしと同じ)。H7if の台で A と並べて 4T だけ回す
    "AN": {"ENOMOTO_MIP_PRELCG": "AN"},
    "AJN": {"ENOMOTO_MIP_PRELCG": "AJN"},
    "APQJN": {"ENOMOTO_MIP_PRELCG": "APQJN"},
    # 前処理の形の損の分け (FcsJ、2026-12-10): A の中身 F・q・H と PRECHAIN L を 1 つずつ
    "U": {"ENOMOTO_MIP_PRELCG": "U"},
    "FU": {"ENOMOTO_MIP_PRELCG": "FU"},
    "qU": {"ENOMOTO_MIP_PRELCG": "qU"},
    "HU": {"ENOMOTO_MIP_PRELCG": "HU"},
    "FqHU": {"ENOMOTO_MIP_PRELCG": "FqHU"},
    "UL": {"ENOMOTO_MIP_PRELCG": "U", "ENOMOTO_MIP_PRECHAIN": "ebLib"},
    "L": {"ENOMOTO_MIP_PRECHAIN": "ebLib"},
    "Uw": {"ENOMOTO_MIP_PRELCG": "Uw"},
    "AUw": {"ENOMOTO_MIP_PRELCG": "AUw"},
    "APQJUw": {"ENOMOTO_MIP_PRELCG": "APQJUw"},
    "APQJUKRomew": {"ENOMOTO_MIP_PRELCG": "APQJUKw", "ENOMOTO_MIP_ROOTLCG": "lo", "ENOMOTO_MIP_ROOTRESTART2": "me"},
    # 根の周りの既定化 (2026-12-10) の決定性の切り分け: 前の既定と、1 つずつ戻した形
    "OLD": {"ENOMOTO_MIP_PRELCG": "0", "ENOMOTO_MIP_ROOTLCG": "0", "ENOMOTO_MIP_ROOTRESTART2": "0"},
    "noP": {"ENOMOTO_MIP_PRELCG": "0"},
    "noR": {"ENOMOTO_MIP_ROOTLCG": "0"},
    "noE": {"ENOMOTO_MIP_ROOTRESTART2": "0"},
    "RR2": {"ENOMOTO_MIP_ROOTRESTART2": "me"},
    # 試作 ENOMOTO_MIP_PRBSIMPLE (analysis/worse_slow_20261212): PRELCG の LCG のプロービングの簡素な形 (fcn) と、細かい締めだけを外す形 (f)
    "PS": {"ENOMOTO_MIP_PRBSIMPLE": "fcn"},
    "PSf": {"ENOMOTO_MIP_PRBSIMPLE": "f"},
    "PSfn": {"ENOMOTO_MIP_PRBSIMPLE": "fn"},
    # CLQEXT_CAP の前の形 (足した文字の総量で比べる上限。既定は正味の増え、analysis/worse_slow_20261212 の 4 節)
    "CAPT": {"ENOMOTO_MIP_CLQEXT_CAP": "total"},
    "B6R": {"ENOMOTO_MIP_LCGBANK": "pieqo6R"},
    "noLPP": {"ENOMOTO_MIP_ROOTLPP": "0"},
    "Ponly": {"ENOMOTO_MIP_ROOTLCG": "0", "ENOMOTO_MIP_ROOTRESTART2": "0"},
    "Ronly": {"ENOMOTO_MIP_PRELCG": "0", "ENOMOTO_MIP_ROOTRESTART2": "0"},
}
sys.path.insert(0, str(D.parent / "cbcimpl_20261029"))
import probs as _p58  # noqa: E402
PROBS = list(_p58.PROBS) + [p for p in (r["problem"] for r in json.loads((D.parent / "lcgproof_20261207/picked.json").read_text())["picked"]) if p not in _p58.PROBS]
SRC = os.environ.get("SCC_SRC", "?")
cfgs = sys.argv[1].split(",") if len(sys.argv) > 1 else list(CFGS)
ths = sys.argv[2].split(",") if len(sys.argv) > 2 else ["4", "1"]
seeds = [int(s) for s in sys.argv[3].split(",")] if len(sys.argv) > 3 else [1, 2]
TL = int(sys.argv[4]) if len(sys.argv) > 4 else 60
OUT = D / os.environ.get("RP_OUT", "res.jsonl")
if os.environ.get("RP_PROBS"): PROBS = [p for p in PROBS if p in os.environ["RP_PROBS"].split(",")]
LOGS = D / "logs"; LOGS.mkdir(exist_ok=True)

done = set()
if OUT.exists():
    for l in OUT.read_text().splitlines():
        if not l.strip(): continue
        r = json.loads(l)
        if r["result"].get("status") not in ("crash", "fetch_error"):
            done.add((r["problem"], r["cfg"], r["seed"], r["src"]))


PAT = re.compile(r"MIP: PRELCG summary|MIP: PRELCG round \d+: (closed|the problem is infeasible)|the presolve LCG continued in the root LP|closed the gap to the prune limit|LCGTHREAD: closed at|ROOTLCG: .*closed true|CLOSESTOP: the tree was closed|objective bisection closed|^LCGTHREAD: \{|MIP: LCGBANK leaves|MIP: literal conflicts: added|MIP: restart")
PROOF = "MIP: LCGPROOF "


def parse(err):
    lines = err.splitlines()
    pf = [l.strip() for l in lines if l.startswith(PROOF)]
    if len(pf) > 400: pf = pf[:100] + pf[-300:]
    keep = [l.strip()[:900] for l in lines if PAT.search(l)]
    ext = [l.strip() for l in lines if l.startswith("LINLEARN_EXT") or l.startswith("REGPROBE: ") or l.startswith("KNOWSCOPE")
           or l.startswith("MIP: REGPROBE") or l.startswith("MIP: PRELCG M:") or l.startswith("MIP: PRELCG summary") or l.startswith("PRETIME total=") or "GAP1 u: LP probing" in l or l.startswith("MIP: STAGEEFF g")][-60:]
    tr = [[float(t), float(z)] for _, t, z in (l.split() for l in lines if l.startswith("MIP-INC ") and len(l.split()) == 3)]
    # 問題の大きさの行 (MIP: REGPROBE size) と再スタートの判定・開始の行は全部残す (HEAD5 の依頼その 4 と大きさの追加)
    size = [l.strip() for l in lines if l.startswith("MIP: REGPROBE size")][:40]
    rst = [l.strip()[:400] for l in lines if l.startswith("MIP: restart check") or re.match(r"MIP: restart \d+ \(", l)][:40]
    return {"lcg": {"proof": pf, "lines": keep[-40:]}, "ext": ext, "trace": tr, "size": size, "rst": rst}


def run(cfg, th, seed, mps):
    env = {key: v for key, v in os.environ.items() if not key.startswith("ENOMOTO_")}
    env.update(CFGS[cfg]); env["ENOMOTO_MIP_THREADS"] = th; env["ENOMOTO_T_MIP_SEED"] = str(seed)
    env["ENOMOTO_MIP_LOG"] = "1"; env["ENOMOTO_MIP_TRACE_INC"] = "1"; env["ENOMOTO_MIP_LCGPROOF"] = "1"; env["ENOMOTO_MIP_DEBUG_PRETIME"] = "1"
    t0 = time.time(); killed = False
    with tempfile.TemporaryFile("w+") as ef:
        pr = subprocess.Popen([sys.executable, str(WT / "scripts/run_miplib_benchmark.py"), "--worker-ours", str(mps), "--time-limit", str(TL), "--threads", th],
                              cwd=WT, env=env, stdout=subprocess.PIPE, stderr=ef, text=True)
        while pr.poll() is None:
            time.sleep(0.5)
            if time.time() - t0 > TL + 300: pr.kill(); killed = True; break
        out, _ = pr.communicate()
        ef.seek(0); err = ef.read()
    try: res = json.loads([l for l in out.splitlines() if l.startswith("{")][-1])
    except Exception: res = {"status": "killed" if killed else "crash", "returncode": pr.returncode}  # noqa: BLE001
    res.update(parse(err))
    return res, err, round(time.time() - t0, 1)


for th in ths:
    for seed in seeds:
        for p in PROBS:
            for cfg in cfgs:
                if (p, f"{cfg}_t{th}", seed, SRC) in done: continue
                mps = rb.fetch(p, WT / ".miplib_cache")
                res, err, wall = run(cfg, th, seed, mps)
                with gzip.open(LOGS / f"{p}_{cfg}_t{th}_s{seed}_{SRC}.log.gz", "wt") as fo: fo.write(err)
                with open(OUT, "a") as f:
                    f.write(json.dumps({"problem": p, "cfg": f"{cfg}_t{th}", "set": "proof", "threads": th, "seed": seed, "tl": TL, "src": SRC, "result": res, "wall": wall,
                                        "at": time.strftime("%m-%d %H:%M:%S")}) + "\n")
                print(p, cfg, th, seed, res.get("status"), res.get("time"), res.get("ext")[-1:] if res.get("ext") else "", flush=True)
