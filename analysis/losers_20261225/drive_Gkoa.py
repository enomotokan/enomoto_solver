"""drive.py の写し (Gkoa の受け持ち: JOBS[18:]、結果は res_Gkoa.jsonl)。
losers (HEAD5 12-25 14:56) の台本: python drive.py [新しい問題を始めない分 (既定 50)]
版 (cfg.BUILD) の作業木 /home/user/es_tip にこのフォルダーを写し、その中から PYTHONPATH をその python/ にして回す。結果は res.jsonl。
回す順 (直列、600 秒、種 1):
- 段 A: 問題ごとに、HiGHS に負けていたスレッド数の側を、先端 (def) と旧版 (prev = a705edf3b9) で続けて回す。先に回す版は問題の番号の偶奇で入れ替える。
- 段 B: 負けていなかったスレッド数の側を先端だけで回す。
負け = sidebyside で (秒+10) の比が 2 以上、または HiGHS だけが解けた (summ.py の「HiGHS だけ解けた」に入る)。
済んだ (問題, 設定) は飛ばす (crash・取得失敗はやり直す)。区切りで止まるのは、計測の合間に push するため。"""
import json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
LIM = float(sys.argv[1]) if len(sys.argv) > 1 else 50
OUT = D / "res_Gkoa.jsonl"
BOTH = ["neos-933966", "neos-4413714-turia", "neos-911970", "nexp-150-20-8-5", "ex9", "satellites2-60-fs", "dano3_5", "swath3", "k1mushroom", "neos-2075418-temuka"]
T1 = ["neos-1171448", "csched008", "unitcal_7", "fiball", "qap10", "tr12-30", "supportcase33", "dano3_3", "fast0507", "traininstance6", "sct2", "net12"]
T4 = ["csched007", "ex10", "supportcase7", "neos-3216931-puriri", "neos-873061", "brazil3"]
PROBS = ["neos-933966", "neos-4413714-turia", "neos-1171448", "csched008", "csched007", "neos-911970", "unitcal_7", "nexp-150-20-8-5", "fiball", "ex9", "ex10",
         "qap10", "tr12-30", "supportcase33", "supportcase7", "satellites2-60-fs", "dano3_3", "dano3_5", "swath3", "fast0507", "traininstance6", "sct2", "net12",
         "k1mushroom", "neos-2075418-temuka", "neos-3216931-puriri", "neos-873061", "brazil3"]  # HEAD5 の挙げた順
assert sorted(PROBS) == sorted(BOTH + T1 + T4)
def lose(p): return ["t1", "t4"] if p in BOTH else ["t1"] if p in T1 else ["t4"]
JOBS = []  # [(問題, [設定, ...]), ...]
for i, p in enumerate(PROBS):
    arms = [a for th in lose(p) for a in ((f"def_{th}", f"prev_{th}") if i % 2 == 0 else (f"prev_{th}", f"def_{th}"))]
    JOBS.append((p, arms))
for p in PROBS:
    rest = [f"def_{th}" for th in ("t1", "t4") if th not in lose(p)]
    if rest: JOBS.append((p, rest))
JOBS = JOBS[18:37]  # Gkoa の受け持ち (FVQq と 12-25 16:38 に分けた後ろ半分。前半 JOBS[:18] は FVQq。19:55 に JOBS[37:] (段 B の後ろ 9 本) を FVQq に戻した)
def done():
    s = set()
    for l in OUT.read_text().splitlines() if OUT.exists() else []:
        r = json.loads(l)
        if r["result"].get("status") not in ("crash", "fetch_error"): s.add((r["problem"], r["cfg"]))
    return s
t0, n = time.time(), 0
for p, arms in JOBS:
    todo = [a for a in arms if (p, a) not in done()]
    if not todo: continue
    if time.time() - t0 > LIM * 60: break
    T = Path("/tmp") / f"shard_losers_{os.getpid()}.json"; T.write_text(json.dumps({"shards": [[[p, a, 1, 600] for a in todo]]}))
    r = subprocess.run([sys.executable, str(D / "run.py"), "0", str(T), str(OUT)], capture_output=True, text=True); T.unlink()
    print("\n".join(l for l in r.stdout.splitlines() if l.startswith(p + " ") or "NG" in l), flush=True)
    if r.returncode: print("止まった", r.returncode, r.stdout[-1500:], r.stderr[-1500:]); sys.exit(1)
    n += 1
print("区切り", n, "組", round((time.time() - t0) / 60), "分", len(done()), "/", sum(len(a) for _, a in JOBS), "本")
