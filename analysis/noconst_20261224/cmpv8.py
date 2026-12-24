"""v8.py の結果の照合: python3 cmpv8.py 問題の表.json [res.jsonl] → 消す前 (b)・後 (n)・消す前の 2 回目 (b2) の表。
比べ方は cmp12.py の cmp と同じ (解けた組は状態・ノード数・目的値・根の下界、時間切れの組は秒を除いたサブ MIP の行とノードの行)。"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
src = (D / "cmp12.py").read_text(); exec(src[src.index("SUB ="):src.index("B = {}")])
F = Path(sys.argv[2]) if len(sys.argv) > 2 else D / "res_v8.jsonl"
R = {(r["problem"], r["seed"], r["arm"]): r for r in map(json.loads, open(F))}
log = lambda a, p, s: gzip.open(D / f"logs/{F.stem[4:]}_{a}_{p}_s{s}.log.gz", "rt").read()
ok = dif = to = miss = 0; hw = [0, 0]
for p, s in json.load(open(sys.argv[1])):
    b, n, b2 = (R.get((p, s, a)) for a in ("b", "n", "b2"))
    if not b or not n: miss += 1; print("未", p, s); continue
    hw = [max(hw[0], b["hwm_mb"]), max(hw[1], n["hwm_mb"])]
    w, k = cmp(p, b["result"], n["result"], log("b", p, s), log("n", p, s))
    if k == "解けた" and not w: ok += 1; continue
    to += k != "解けた"
    v = cmp(p, b["result"], b2["result"], log("b", p, s), log("b2", p, s))[0] if b2 else None
    u = cmp(p, b2["result"], n["result"], log("b2", p, s), log("n", p, s))[0] if b2 else None
    dif += bool(w)
    print("違う" if w else "同じ", f"{p} s{s}", k, "| b-n:", *(w or ["同じ"]), "| b-b2:", *(["未"] if v is None else v or ["同じ"]), "| b2-n:", *(["未"] if u is None else u or ["同じ"]))
print(f"解けて一致 {ok}、時間切れ {to}、違う {dif}、未 {miss}、記憶の最大 b {hw[0]} n {hw[1]} MB")
