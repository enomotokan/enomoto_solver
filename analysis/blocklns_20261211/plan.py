"""blocklns の計測の分担を作る: python plan.py → shards_T.json (対象 21 問、600 秒) と shards_P.json (P58、60 秒)。
- T: 親の挙げた 6 問 (highschool1-aigio・physiciansched3-3・gfd-schedulen180f7d50m30k18・triptim1・nursesched-medium-hint03・academictimetablesmall) と、
  rel240c (analysis/rel240c_20261204) の def_t4 で解なし (目的値なし) の 26 問から、当方が実行不能を示した 3 問 (bnatt500・fhnw-binpack4-4・neos859080) と
  MIPLIB で実行不能の 4 問 (cryptanalysiskb128n5obj14・neos-2075418-temuka・neos-3402454-bohle・neos-3988577-wolgan) を除いた 19 問の和 (重なり 4 問、計 21 問)。
  {1T, 4T} × 種 1〜3 × {def, blk}、それに種 1 だけ cst (ALNS-CP の制約で選ぶ近傍、比べ用)。
- P: P58 (analysis/scipslow_20261119/shards_P.json の 58 問) × {1T, 4T} × 種 1〜3 × {def, blk}、60 秒。
- S: 解探しの組 (analysis/primalset_20261211/problems.json の 56 問) のうち T に入らない 35 問 × {1T, 4T} × 種 1〜3 × {def, blk}、600 秒
  (HEAD5 の指示、12-11。T の 21 問は 56 問に全部入るので T の結果を使う)。
- A (段 A のふるい、HEAD5 の指示 12-11): T の 21 問 × 4T × 種 1 × {def, blk}、600 秒を 2 分担 (問題名の順で交互)。shards_A.json は手で作った (この台本では作らない)。
同じ (問題, 種, スレッド数) の設定は同じ分担に入れる (台の違いが比べに入らないように)。"""
import json
from pathlib import Path
D = Path(__file__).resolve().parent
A = D.parent
SIX = ["highschool1-aigio", "physiciansched3-3", "gfd-schedulen180f7d50m30k18", "triptim1", "nursesched-medium-hint03", "academictimetablesmall"]
NINETEEN = ["app1-2", "bab2", "bab6", "cryptanalysiskb128n5obj16", "gfd-schedulen180f7d50m30k18", "highschool1-aigio", "neos-1354092", "neos-3656078-kumeu",
            "neos-5104907-jarama", "ns1644855", "ns1952667", "peg-solitaire-a3", "physiciansched3-3", "rail01", "rail02", "square47", "supportcase19",
            "supportcase22", "triptim1"]
T = sorted(set(SIX) | set(NINETEEN))
assert len(T) == 21, len(T)
P58 = sorted({x[0] for s in json.loads((A / "scipslow_20261119/shards_P.json").read_text())["shards"] for x in s})
assert len(P58) == 58
def deal(groups, n, est):
    """組 (設定の並び) を見積りの重い順に、いちばん軽い分担へ配る"""
    shards = [[] for _ in range(n)]
    load = [0.0] * n
    for g in sorted(groups, key=lambda g: -sum(est(r) for r in g)):
        k = min(range(n), key=lambda i: load[i])
        shards[k].extend(g)
        load[k] += sum(est(r) for r in g)
    return shards, [round(x / 3600, 2) for x in load]
gT = []
for p in T:
    for th in ("t1", "t4"):
        for s in (1, 2, 3):
            g = [[p, f"def_{th}", s, 600], [p, f"blk_{th}", s, 600]]
            if s == 1:
                g.append([p, f"cst_{th}", s, 600])
            gT.append(g)
shT, hT = deal(gT, 10, lambda r: 630.0)
(D / "shards_T.json").write_text(json.dumps({"shards": shT, "est_hours": hT}, indent=0))
gP = [[[p, f"def_{th}", s, 60], [p, f"blk_{th}", s, 60]] for p in P58 for th in ("t1", "t4") for s in (1, 2, 3)]
shP, hP = deal(gP, 2, lambda r: 45.0)
(D / "shards_P.json").write_text(json.dumps({"shards": shP, "est_hours": hP}, indent=0))
S56 = json.loads((A / "primalset_20261211/problems.json").read_text())
S = sorted(set(S56) - set(T))
assert len(S) == 35, len(S)
gS = [[[p, f"def_{th}", s, 600], [p, f"blk_{th}", s, 600]] for p in S for th in ("t1", "t4") for s in (1, 2, 3)]
shS, hS = deal(gS, 14, lambda r: 630.0)
(D / "shards_S.json").write_text(json.dumps({"shards": shS, "est_hours": hS}, indent=0))
print("T", len(T), sum(map(len, shT)), hT)
print("S", len(S), sum(map(len, shS)), hS)
print("P", len(P58), sum(map(len, shP)), hP)
