"""値 1 つずつの確かめの作業表 (jobs_scr_{0..3}.json) を作る。python3 mk_screen_pre.py [札の接頭辞 値,値,...]
数えの走 (res_cnt_*.jsonl の logs) の DYNPRE の行から、値ごとに「外すと変わる」回のある問題を、変わる回の割合の大きい順でなく、既定が 4〜90 秒の問題を先に、秒の短い順に 5 問まで取り、
サブ MIP の多い 3 問 (10teams・h80x6320d・neos-860300) を足す。数えのない値は判断のよく変わる 5 問の共通の組を使う。"""
import ast, collections, glob, gzip, json, re
from pathlib import Path
D = Path(__file__).resolve().parent
KEY = {"clqlit": "CLQ_ROW_LITS", "clqedge": "CLQ_ROW_EDGES", "clqext": "CLIQUE_EXTEND_MAX", "peqr": "PROBE_EQUIV_ROUNDS", "pwork": "PROBE_WORK_SUB",
       "lrow0": "LARGE_PRESOLVE_ROWS", "lrow1": "LARGE_PRESOLVE_ROWS", "forceq": "FORCEQ_MAXLEN", "orbr": "ORBPP_MIN_ROWS", "orbc": "ORBPP_MIN_COLS", "repw": "REPROBE_WORK",
       "s3gap": "S3GAP", "rmgap": "RENS_MORE_GAP", "rmmult": "RENS_MORE_MULT", "rinsf": "RINS_FILL_MIN", "rensf": "RENS_OLD_FILL", "nrlow": "NOINC_RENS_LOW",
       "sfnb": "SUBFIX_NBACK", "sfretry": "SUBFIX_RETRY_MIN", "rlurk": "RRC_LURK", "topass": "TWOOPT_PASSES", "wcto": "WC_TWOOPT", "wcr": "WC_ROUND",
       "wcro": "WC_ROUND_OBJP", "wcf": "WC_FIX", "wcrrc": "WC_RRC", "wcvb": "WC_VB01", "lmr": "LOCALMIP_RESTART", "alns": "ALNS_CALLS100", "opt": "OBJP_RR_TIME",
       "gap1r": "GAP1_ROUNDS", "dens": "DENSE_DENSITY", "rrone": "RR_TRIES"}
NOKEY = ["dstk", "pstk", "eqr", "prrmax", "ropmin", "roppass", "fpit", "fp3", "domrep"]  # rstexp は 4T だけなので別
# 門 (閾値以上なら通す) の値: 外す = いつも通す側なので、変わるのは「当たらなかった」回 (dyncount_pre の「外すと変わる」は逆の側)
GATE_PASS = {"orbr", "rinsf", "rensf", "nrlow", "sfretry", "rlurk", "rmgap", "s3gap", "lrow1"}
SUB = ["10teams", "h80x6320d", "neos-860300"]
COMMON = ["timtab1", "binkar10_1", "fiber", "misc07", "p200x1188c"]
T = collections.defaultdict(lambda: collections.defaultdict(lambda: [0] * 5))
for f in glob.glob(str(D / "logs/cnt_*_s1_ours.log.gz")):
    p = re.search(r"cnt_(.*)_s1_ours", f).group(1)
    for l in gzip.open(f, "rt", errors="replace"):
        if l.startswith("DYNPRE {"):
            for k, v in ast.literal_eval(l[7:]).items():
                T[k[2:]][p] = [a + b for a, b in zip(T[k[2:]][p], v)]
sec = {}
for f in glob.glob(str(D / "res_cnt_*.jsonl")):
    for l in open(f):
        r = json.loads(l); sec[r["problem"]] = r["result"].get("time") or 120
use = {}
for n, k in KEY.items():
    ps = [p for p, v in T[k].items() if (v[0] - v[1] if n in GATE_PASS else v[4]) > 0]
    use[n] = sorted(ps, key=lambda p: (sec.get(p, 999) < 4, sec.get(p, 999) > 90, sec.get(p, 999)))[:5]
    print(n, k, len(ps), use[n])
for n in NOKEY: use[n] = COMMON
use["prrmax"] = ["30n20b8", "neos-827175", "swath1", "misc07", "nw04"]
use["ropmin"] = use["roppass"] = ["hypothyroid-k1", "fiber", "p200x1188c", "mc11", "physiciansched6-2"]
use["fpit"] = use["fp3"] = ["30n20b8", "timtab1", "supportcase26", "rout", "physiciansched6-2"]
use["domrep"] = ["air03", "nw04", "fiber"]
if __name__ == "__main__":
    probs = collections.defaultdict(list)
    for n, ps in use.items():
        for p in dict.fromkeys(ps + SUB): probs[p].append(n)
    lanes = [[] for _ in range(4)]; load = [0.0] * 4
    for p in sorted(probs, key=lambda p: -sec.get(p, 120) * (len(probs[p]) + 1)):
        k = load.index(min(load)); load[k] += min(sec.get(p, 120), 120) * (len(probs[p]) + 1)
        lanes[k] += [[p, "ours", 1, 200, "scr_def", {}]] + [[p, "ours", 1, 200, f"scr_{n}", {"ENOMOTO_MIP_NOCONST": n}] for n in probs[p]]
    for k in range(4): json.dump(lanes[k], open(D / f"jobs_scr_{k}.json", "w"))
    print([len(l) for l in lanes], [round(x) for x in load])
