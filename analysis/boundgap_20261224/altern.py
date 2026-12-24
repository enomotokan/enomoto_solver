"""「根のカット → 木 (根の段と同じ手間) → 閉じなければ根へ戻る → 木を倍」の机上の確かめ (HEAD5 の依頼 12-24)。
python3 altern.py <ログ...>
R = 木の始まりまでの秒 (TRSTAT の outer。前処理・根の LP・カット・発見的解法・木の前の再スタートを含む)。Rc = そのうち最後のカットのループの秒。
木の秒 = 木の始まりから終わりまで (木の途中の再スタートも木の側に数える)。伸びは |最適値| で割る。
根の率 = 木の直前のカットのループの後 5 ラウンドの伸び ÷ 秒。木の率 = 木の始まりから k·R までの下界の伸び ÷ (k·R)。"""
import json, math, re, sys
from pathlib import Path
from logparse import _open
import treegrow as G
CT = G.CT


def load(f):
    T, res = G.trees(f); X = None; loops = []; ct = []; off = 0.0; tro = []
    for l in _open(f):
        if m := CT.match(l):
            x = (int(m[1]), float(m[2]), float(m[4]))
            while ct and (ct[-1][0] >= x[0] or ct[-1][2] > x[2]): ct.pop()
            ct.append(x)
        elif l.startswith("CUTSTOP") and X is None:
            c = json.loads(l[8:]); loops.append((ct + [(c["rounds"], c["obj1"], c["t"])], c["reason"])); ct = []
        elif m := re.match(r"TRSTAT: tree start outer (\S+) solve (\S+)", l):
            tro.append(float(m[1]) - float(m[2])); X = X or float(m[1])
    return T, res, X, loops, tro


def main(files):
    rows = []
    for f in files:
        m = re.match(r"(?:m_|p58nc_def_)(.+?)(?:_s(\d+))?_ours\.log\.gz", Path(f).name)
        T, res, X, loops, tro = load(f); p = m[1]
        if res is None: continue
        U = res["objective"] if res["status"] == "optimal" else G.solu.get(p, {}).get("value")
        end = res["time"]; solved = res["status"] in ("optimal", "infeasible")
        r = dict(p=p, solved=solved, X=X, end=end, tree=None if X is None else max(0.0, end - X), nodes=res.get("nodes")); rows.append(r)
        if X is None or U is None or not loops or not T: continue
        L, why = loops[-1]; sc = max(1.0, abs(U)); y = L[-6:]
        r["Rc"] = L[-1][2] - L[0][2]; r["why"] = why; r["rr"] = max(0.0, y[-1][1] - y[0][1]) / sc / max(y[-1][2] - y[0][2], 1e-3) if len(y) > 1 else 0.0
        pts = []  # (木の始まりからの秒, 下界): 木ごとの行をつなぎ、累積の最大
        for t, o in zip(T, tro):
            P, _ = G.clean(t) if t["tk"] else ([], 0); mm = math.inf; ml = []
            for s, n, v in reversed(t["ml"]): mm = min(mm, v); ml.append((s, mm))
            pts += [(s + o - X, v) for n, v, s, _ in P] + [(s + o - X, v) for s, v in ml]
        pts.sort(); b0 = T[0]["b0"]; r["b0"] = b0
        def lb(t):
            return max([b0] + [v for s, v in pts if s <= t])
        r["tr"] = {k: max(0.0, lb(k * X) - b0) / sc / (k * X) for k in (1, 2, 4)}
        c = max(r["Rc"], 1e-3); r["trc"] = {k: max(0.0, lb(k * c) - b0) / sc / (k * c) for k in (1, 2, 4)}
    return rows


if __name__ == "__main__":
    R = main(sys.argv[1:])
    json.dump(R, open("/tmp/claude-0/s/787853446234/scratchpad/altern.json", "w"))
    S = [r for r in R if r["solved"]]; t = [r for r in S if r["X"] is not None and r["nodes"] > 1]
    print("行", len(R), "解けた", len(S), "うち木のある", len(t), "根で終わり", len(S) - len(t), "時間切れ", len(R) - len(S))
    for k in (1, 2, 4, 8): print(f"木の秒 <= {k}R: 解けた木のうち {sum(r['tree'] <= k * r['X'] for r in t)}/{len(t)}", f"(Rc で {sum(r['tree'] <= k * r.get('Rc', 0) for r in t)})")
    print("| 問題 | 終わり | R 秒 | Rc 秒 | 木 秒 | 木÷R | 根の率 | 木の率 1R | 2R | 4R | 判定 R の 1/2/4 倍 | 判定 Rc の 1/2/4 倍 |\n|---|---|---|---|---|---|---|---|---|---|---|---|")
    F = lambda x: "-" if x is None else f"{x:.2g}"
    def judge(r, base, tr):  # 解 = その手間までに閉じた、切 = その番が終わる前に時間切れ、戻・続 = 率の比べ
        o = []
        for k in (1, 2, 4):
            if base is None or tr is None: o.append("-"); continue
            o.append(("解" if r["solved"] else "切") if r["tree"] <= k * base else "戻" if tr[k] < r["rr"] else "続")
        return o
    for r in R:
        if r["X"] is None or r["nodes"] <= 1: continue
        r["jR"], r["jC"] = judge(r, r["X"], r.get("tr")), judge(r, r.get("Rc"), r.get("trc"))
        print(f"| {r['p']} | {'解' if r['solved'] else '切'} | {r['X']:.1f} | {F(r.get('Rc'))} | {r['tree']:.1f} | {r['tree'] / r['X']:.1f} | {F(r.get('rr'))} | {F(r.get('tr', {}).get(1))} | {F(r.get('tr', {}).get(2))} | {F(r.get('tr', {}).get(4))} | {'/'.join(r['jR'])} | {'/'.join(r['jC'])} |")
    for nm, j, b in (("R", "jR", "X"), ("Rc", "jC", "Rc")):
        print(f"\n番の長さ {nm}: 解けた木 {len(t)}")
        for i, k in enumerate((1, 2, 4)):
            ok = [r for r in t if j in r and r[j][i] != "-"]; bk = [r for r in ok if r[j][i] == "戻"]; ko = [r for r in ok if r[j][i] == "続"]
            near = [r["p"] for r in bk if r["tree"] <= 2 * k * r[b]]
            print(f"  {k} 倍の時点: 閉じた {sum(r[j][i] == '解' for r in ok)}・続ける {len(ko)}・戻る {len(bk)}。戻るのうち、あと同じ手間までで閉じたはず {len(near)}: {near}")
