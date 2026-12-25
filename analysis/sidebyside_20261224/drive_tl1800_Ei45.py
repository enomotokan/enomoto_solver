"""制限時間を延ばすと比がどう変わるか (HEAD5 12-25): 600 秒・4T で当方・HiGHS とも時間切れだった 113 問から HEAD5 が無作為に選んだ 16 問を、
4T・制限 1800 秒・種 1 で、当方 (def_t4、版 cfg.BUILD = a705edf3b9) と HiGHS (highs_t4、1.16.1) を続けて解く (Ei45)。
drive_Ei45.py と同じく、版の作業木にこのフォルダーを写し、その中から PYTHONPATH をその python/ にして回す:
    python drive_tl1800_Ei45.py [何問で止めるか (既定 16)] [新しい問題を始めない分 (既定 55)]
結果は res_tl1800_Ei45.jsonl (run.py が状態・秒・目的値・下界・最大 RSS を書く)。2 本そろった問題は飛ばす。
先に走らせる腕は、問題の番号の偶奇で入れ替える。1 問は長くて 2 × (1800 + 打ち切りの余裕) 秒。"""
import collections, json, os, subprocess, sys, time
from pathlib import Path
D = Path(__file__).resolve().parent
N = int(sys.argv[1]) if len(sys.argv) > 1 else 16
LIM = float(sys.argv[2]) if len(sys.argv) > 2 else 55
TL = 1800
PROBS = ["neos-2657525-crna", "cost266-UUE", "neos-3402454-bohle", "savsched1", "supportcase22", "supportcase12", "neos-5107597-kakapo", "eilA101-2",
         "neos-2746589-doon", "ns1952667", "tbfp-network", "sp98ar", "neos-5114902-kasavu", "cryptanalysiskb128n5obj14", "neos-3754480-nidda", "roi5alpha10n8"]
OUT = D / "res_tl1800_Ei45.jsonl"
# 後ろの 6 問 (11〜16 問目: tbfp-network・sp98ar・neos-5114902-kasavu・cryptanalysiskb128n5obj14・neos-3754480-nidda・roi5alpha10n8) は GGo5 が回す (HEAD5 の割り振り 12-25)。
# こちらは 1〜10 問目だけ (環境変数 LAST で変えられる、1 始まり)
LAST = int(os.environ.get("LAST", "10"))
def full(p):
    g = collections.defaultdict(set)
    for l in OUT.read_text().splitlines() if OUT.exists() else []:
        r = json.loads(l)
        if r["problem"] == p and r["result"].get("status") not in ("crash", "fetch_error"): g[r.get("boot")].add(r["cfg"])
    return any(len(c) == 2 for c in g.values())
t0, n = time.time(), 0
for i, p in enumerate(PROBS):
    if i >= LAST: break
    if full(p): continue
    if n >= N or time.time() - t0 > LIM * 60: break
    arms = ["def_t4", "highs_t4"] if i % 2 == 0 else ["highs_t4", "def_t4"]
    T = Path("/tmp") / f"shard_tl1800_Ei45_{os.getpid()}.json"; T.write_text(json.dumps({"shards": [[[p, a, 1, TL] for a in arms]]}))
    # --retake=tl1800: run.py が済んだ行を探すのを出力 (res_tl1800_Ei45.jsonl) だけにする。付けないと Gkoa の res_s0.jsonl の 600 秒の行を
    # 済みとみなし、上限の違いを見ずに飛ばす (neos-3402454-bohle・eilA101-2・tbfp-network・cryptanalysiskb128n5obj14)。行には "retake": "tl1800" が付く
    r = subprocess.run([sys.executable, str(D / "run.py"), "0", str(T), str(OUT), "--retake=tl1800"], capture_output=True, text=True); T.unlink()
    print(f"[{i + 1}]", "\n".join(l for l in r.stdout.splitlines() if l.startswith(p + " ") or "NG" in l), flush=True)
    if r.returncode: print("止まった", r.returncode, r.stderr[-1500:]); sys.exit(1)
    if not full(p): print(p, "は 2 本そろっていない (crash・取得失敗)", flush=True)
    n += 1
print("区切り", n, "問", round((time.time() - t0) / 60), "分")
