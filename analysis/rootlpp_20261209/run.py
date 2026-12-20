"""根の後の LP プロービング (試作 ENOMOTO_MIP_ROOTLPP、HEAD5 の依頼 2026-12-09) の計測 (analysis/prelcgdef_20261209/run.py の写し):
SCC_SRC=<コミット> python analysis/rootlpp_20261209/run.py [設定,...] [スレッド数,...] [種,...] [上限秒 (既定 60)]
- 問題は P58 (analysis/cbcimpl_20261029/probs.py) と analysis/lcgproof_20261207/picked.json の 19 問を合わせた 69 問。(問題, スレッド数, 種) ごとに設定を続けて回す (同じ機械の同じころに並べるため)。結果は res.jsonl に 1 行ずつ足す。
- 止めても同じコマンドで続きから回る (同じ (問題, 設定, スレッド数, 種, 版) の行があれば飛ばす)。
- 1 回の求解は scripts/run_miplib_benchmark.py --worker-ours、上限 + 300 秒で打ち切り。stderr から次を結果に残す:
  診断 LCGPROOF の行と閉じた理由の行 (analysis/lcgproof_20261207/run.py の pick と同じ形、result.lcg)、LINLEARN_EXT の行 (result.ext)。
  暫定解の履歴は result.trace (ENOMOTO_MIP_TRACE_INC)。行の cfg は「設定_t スレッド数」(lcgproof の summ.py と同じ形)。ログは logs/ (コミットしない)。
- 前処理の秒は診断 ENOMOTO_MIP_DEBUG_PRETIME の `PRETIME total=` の行 (result.ext)。前処理の LP による固定の秒・LP の数は `MIP: LP probing pass` の行 (result.ext)。前処理の LCG の秒は `MIP: PRELCG summary` の行。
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
    # 試作 ENOMOTO_MIP_ROOTLPP: 根の後の LP プロービング (遠い側だけ)
    "R": {"ENOMOTO_MIP_ROOTLPP": "1"},
    # 両側を試し、子の LP の値を擬似費用に入れる
    "Rbp": {"ENOMOTO_MIP_ROOTLPP": "bp"},
    # 4T の本命: 根のカットのループと並べて手伝い 1 本で回し、打ち切り値を越えた子の LP の行を LCG に渡す (空いたコアがなければ R と同じ)
    "Rtw": {"ENOMOTO_MIP_ROOTLPP": "tw"},
    # HEAD5 の 2026-12-10 の追加 (利用者の案): 前処理の LP による固定を切り (`x`)、その分を根の後の Rtw に置き換える
    "Rtwx": {"ENOMOTO_MIP_ROOTLPP": "twx"},
    # FcsJ の新形 (prelcgeff の APQJUKRome) と、それに Rtw・Rtwx を足したもの (HEAD5 の 2026-12-10 の比べ)
    "N": {"ENOMOTO_MIP_PRELCG": "APQJUK", "ENOMOTO_MIP_ROOTLCG": "lo", "ENOMOTO_MIP_ROOTRESTART2": "me"},
    "NRtw": {"ENOMOTO_MIP_PRELCG": "APQJUK", "ENOMOTO_MIP_ROOTLCG": "lo", "ENOMOTO_MIP_ROOTRESTART2": "me", "ENOMOTO_MIP_ROOTLPP": "tw"},
    "NRtwx": {"ENOMOTO_MIP_PRELCG": "APQJUK", "ENOMOTO_MIP_ROOTLCG": "lo", "ENOMOTO_MIP_ROOTRESTART2": "me", "ENOMOTO_MIP_ROOTLPP": "twx"},
    # 試作 RLPPU (根の後の LP プロービングの各回の直前に最新の暫定値で目的の伝播・被約費用の固定を当てる)
    # 試作 LCGZERO (analysis/worse_dual_20261211 の 7 節): 根の周りの LCG が成果 0 の回を続ける間は取り分を縮める (既定の上に)
    "Z": {"ENOMOTO_MIP_LCGZERO": "pl"},
    "Zp": {"ENOMOTO_MIP_LCGZERO": "p"},
    "Zl": {"ENOMOTO_MIP_LCGZERO": "l"},
    # TRGAIN の 3 腕比べ (analysis/trgain_20261212): 今の既定 (D)・TREEEFF の f なし・TRGAIN r (守り R の代わりの入口)
    "Fno": {"ENOMOTO_MIP_TREEEFF": "rpshg"},
    "TR": {"ENOMOTO_MIP_TRGAIN": "r"},
    # 衝突解析の休みの判定を前の形 (1 スレッドでも壁時計の秒) に戻す (analysis/trgain_20261212、eil33-2 1T の決定性の直しの比べ先)
    "CW": {"ENOMOTO_MIP_CONFLICT_REST_WALL": "1"},
    # 試作 PROPROW s (analysis/worse_dual_20261211 の 12 節): プロービングの前に疎化を 2 つに分ける
    "S": {"ENOMOTO_MIP_PROPROW": "s"},
    # 疎化の同点の倍率の選び方 (analysis/slow240e_20261219 の deep2.md 6 節): 試作 SPARSIFY_TIE=a
    "TA": {"ENOMOTO_MIP_SPARSIFY_TIE": "a"},
    # 暫定解が良くなるたびに大域の境界で目的の行と行を伝播する (analysis/slow240e_20261219 の deep2.md 9 節、turia で 300 秒内に解けた): 試作 OBJPROP_REDO=g
    "OG": {"ENOMOTO_MIP_OBJPROP_REDO": "g"},
    "B": {"ENOMOTO_MIP_PROPB": "rctl"},
    "OGB": {"ENOMOTO_MIP_OBJPROP_REDO": "g", "ENOMOTO_MIP_PROPB": "rctl"},
    # 2026-12-20 に g が既定になった後の比べ: G0 = 前の既定 (g なし)、BG0 = B で g なし
    "G0": {"ENOMOTO_MIP_OBJPROP_REDO": "0"},
    "BG0": {"ENOMOTO_MIP_OBJPROP_REDO": "0", "ENOMOTO_MIP_PROPB": "rctl"},
    # LCGLEAFLEN の後退 (app1-2 の根の LP 130 秒) を避けるときの両腕
    "D0": {"ENOMOTO_MIP_LCGLEAFLEN": "0"},
    "S0": {"ENOMOTO_MIP_PROPROW": "s", "ENOMOTO_MIP_LCGLEAFLEN": "0"},
    # ほとんど平行な行の誤答の直し (analysis/nearpar_20261212) の前の形: 微小係数を右辺を動かさずに捨てる・交差の閾値 1e-9・PRR_TIGHT を成果で止めない
    "NP0": {"ENOMOTO_PRESOLVE_NEARPAR": "0", "ENOMOTO_T_PRESOLVE_CROSS_EPS": "1e-9"},
    # 試作 DUAL_TIGHT_INEQ (analysis/slow_coll_20261219/nsrand-ipx.md 5 節): 双対の議論で不等式の行を等式に上げる (目的列の代入で刻みが出る)
    "DT": {"ENOMOTO_MIP_DUAL_TIGHT_INEQ": "1"},
    "NRtwxU": {"ENOMOTO_MIP_PRELCG": "APQJUK", "ENOMOTO_MIP_ROOTLCG": "lo", "ENOMOTO_MIP_ROOTRESTART2": "me", "ENOMOTO_MIP_ROOTLPP": "twx", "ENOMOTO_MIP_RLPPU": "a"},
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
# RP_PROBS は P58・lcgproof の外の問題 (cod105 など) も名で指せる
if os.environ.get("RP_PROBS"): PROBS = os.environ["RP_PROBS"].split(",")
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
           or l.startswith("MIP: REGPROBE") or l.startswith("MIP: PRELCG M:") or l.startswith("MIP: PRELCG summary") or l.startswith("PRETIME total=") or "GAP1 u: LP probing" in l or l.startswith("MIP: STAGEEFF g") or l.startswith("MIP: ROOTLPP") or l.startswith("MIP: STAGEEFF r") or l.startswith("MIP: restart ") or l.startswith("MIP: LP probing pass")][-60:]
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
