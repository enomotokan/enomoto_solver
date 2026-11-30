"""why1t 12 節: 「再スタートしなかった場合」との比べから、木の中の再スタートを得・害に分け、その再スタートの時点の量と並べる。

使い方: python label.py RES1.jsonl[,RES2...] LOGDIR
  RES には基準 (名前に cap がない) と cap つきの組が入っている (同じ問題・種)。cap つきの名前は {基準}_cap{n} か g0cap{n} (基準 g0)。
  cap n で止めたのは、番号 n + 1 の再スタート (と、それ以降)。その再スタートの時点の量を基準のログから取る (feat.py)。

得・害の決め方 (基準が「再スタートした」形、cap が「しなかった」形):
- 両方解けた: 秒の比 base / cap (同じ機械で回した組)。0.9 未満なら得、1.1 超なら害、その間は同じ程度 (揺れの幅の目安。判定には使わない)。
- 片方だけ解けた: 解けたほうの勝ち。
- 両方時間切れ: 最後のギャップ (|ub − lb| / |ub|) の比。
"""
import json, math, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from feat import feats  # noqa: E402


def gap(res):
    try:
        ub, lb = float(res["objective"]), float(res["bound"])
        return abs(ub - lb) / max(abs(ub), 1e-9)
    except (KeyError, TypeError, ValueError):
        return float("inf")


def main():
    rows = {}
    for f in sys.argv[1].split(","):
        for l in Path(f).read_text().splitlines():
            if l.strip():
                r = json.loads(l); rows[(r["problem"], r["seed"], r["cfg"])] = r
    L = Path(sys.argv[2])
    out = []
    for (p, s, c), r in sorted(rows.items()):
        if "cap" not in c:
            continue
        base = c.split("_cap")[0] if "_cap" in c else "g0"
        n = int(c.split("cap")[1])
        if (p, s, base) not in rows:
            continue
        a, b = rows[(p, s, base)]["result"], r["result"]
        sa, sb = a.get("status") == "optimal", b.get("status") == "optimal"
        if sa and sb:
            ratio = a["time"] / max(b["time"], 1e-9); kind = "time"
        elif sa != sb:
            ratio = 0.0 if sa else float("inf"); kind = "solved"
        else:
            ga, gb = gap(a), gap(b); ratio = ga / gb if gb > 0 else (1.0 if ga == 0 else float("inf")); kind = "gap"
        lab = "得" if ratio < 0.9 else ("害" if ratio > 1.1 else "同")
        fs = feats(L / f"{p}_{base}_s{s}.log.gz")
        tgt = [x for x in fs if x["idx"] == n + 1]
        later = [x for x in fs if x["idx"] is not None and x["idx"] > n + 1]
        out.append((p, s, base, n, lab, kind, ratio, tgt[0] if tgt else None, len(later)))
    cols = ["node", "k", "m", "free0", "nra", "tcuts", "newly", "q", "est_left", "open", "gap", "rootgap", "slope", "cuts", "kept", "pc_obs", "rootjump"]
    print("problem\tseed\tbase\tcap\tlabel\tby\tratio\tlater\t" + "\t".join(cols))
    for p, s, base, n, lab, kind, ratio, t, nl in out:
        vals = ["-"] * len(cols) if t is None else [f"{t[c]:.4g}" if isinstance(t[c], float) else str(t[c]) for c in cols]
        print(f"{p}\t{s}\t{base}\t{n}\t{lab}\t{kind}\t{ratio:.3g}\t{nl}\t" + "\t".join(vals))


if __name__ == "__main__":
    main()
