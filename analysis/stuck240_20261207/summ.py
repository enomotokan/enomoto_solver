"""stuck240 の集計 (2026-12-07): python analysis/stuck240_20261207/summ.py > summ.txt (README の表の元)。stages.json も書く。
res_s*.jsonl (今の既定 def と HiGHS 1.15.1、{1, 4} スレッド、種 1、600 秒) と logs/ を読む。
1. 負けた問題の一覧 (スレッドごと)。どちらも同じ台で続けて回した 4 回を比べる。
   - 遅い: どちらも解けて、(当方 + 1) / (HiGHS + 1) ≥ 1.5。
   - HiGHS だけ解けた。
   - どちらも時間切れで、当方の主ギャップ |z − z*| / max(|z|, |z*|) (解なしは 1、z* は solu.json) が HiGHS の 1.5 倍以上かつ 0.005 以上大きい。
   あわせて、候補 53 問の中でのずらし幾何平均の比 (ずらし 10 秒、時間切れは 600 秒) と解けた数 (選んだ集合なので全体の比ではない)、
   当方だけ解けた・速い問題 (候補の中で勝った問題) と、目的値の食い違いを出す。
2. 負けた回の段階の秒: analysis/bighighs_20261201/stages.py を使う。今の既定のログには「tree search with」の行がないので、
   「TRSTAT: tree start outer X solve Y」を木の始まり (Y 秒) として読む。段階は bighighs/table.py と同じ
   (前処理 = premip + pre_in、根の LP = 最初の根の LP、根の残り = 全体 − 前処理 − 根の LP − 木 (カット・根の発見法・裏のカットの待ち・再スタートの根)、木)。
   ほかに: 当方の根の下界 (root_bound) と HiGHS の根の下界 (木の表で処理済みのノードが正の最初の行の BestBound)、最初の解の時刻、
   最後の上下界、ノード数・ノードあたりの秒、最大 RSS。
3. 型 (bighighs の A〜H) を規則で付ける (主な型 1 つ + 付く型):
   段階ごとに「当方 − HiGHS」の秒を出し、いちばん大きい段階で主な型を決める (前処理 → E、根の LP → F、根の残り → C、木 → D。
   いちばん大きい差が 5 秒と当方の全体の 1 割の大きいほうに届かなければ D)。
   付く型: A = 当方の最初の解が HiGHS の最初の解より 30 秒以上かつ 2 倍以上遅い、または解なし、
   または最適 (相対 1e-4) に届いた時刻が HiGHS の 2 倍以上かつ 10 秒以上遅く当方の全体の半分以上 (届かなかったも含む)。
   A が付き、当方の時間の半分以上が最適の解を見つける前なら主な型を A にする (解けた回も)。
   B = 根の下界の閉じ方 (|root − z*| の相対) が HiGHS より 0.5% 以上悪い。G = 前処理の後の nnz が HiGHS の 1.3 倍以上。
   H = 最大 RSS が HiGHS の 4 倍以上かつ 4 GB 以上、または -9 の crash。
   時間切れの回 (ギャップ負け・HiGHS だけ解けた) は、A が付けば主な型を A に、根の閉じ方の差 (B) が付けば次に B とする。"""
import glob, json, math, re, sys
from pathlib import Path
import importlib.util
D = Path(__file__).resolve().parent
TL, SH = 600.0, 10.0
_sp = importlib.util.spec_from_file_location("bhstages", D.parent / "bighighs_20261201/stages.py")
bh = importlib.util.module_from_spec(_sp); _sp.loader.exec_module(bh)
_text = bh.text
def _text2(p):
    t = _text(p)
    return re.sub(r"^TRSTAT: tree start outer [0-9.]+ solve ([0-9.]+).*$", r"MIP: tree search with (\1s)", t, flags=re.M)
bh.text = _text2

R = {}
for g in sorted(glob.glob(str(D / "res_s*.jsonl"))) + sorted(glob.glob(str(D / "res_retake_*.jsonl"))):
    for l in open(g, encoding="utf-8"):
        if not l.strip(): continue
        r = json.loads(l); key = (r["problem"], r["cfg"])
        if key in R and R[key].get("retake") and not r.get("retake"): continue
        if key not in R or r.get("retake") or str(r["result"].get("status")).lower() not in ("crash", "fetch_error"): R[key] = r
SOLU = json.loads((D / "solu.json").read_text())
PICK = json.loads((D / "picked.json").read_text())
def st(r): return str(r["result"].get("status") or "").lower()
def solved(r): return st(r) in ("optimal", "infeasible")
def t(r): return min(r["result"].get("time") or TL, TL) if solved(r) else TL
def obj(r):
    v = r["result"].get("objective"); return v if isinstance(v, (int, float)) and math.isfinite(v) else None
def zs(p):
    s = SOLU.get(p); return s["value"] if s and isinstance(s.get("value"), (int, float)) else None
def rgap(z, zz):
    if z is None or zz is None: return 1.0
    if z * zz < 0: return 1.0
    d = max(abs(z), abs(zz)); return 0.0 if d == 0 else abs(z - zz) / d
f1 = lambda x: "—" if x is None else (f"{x:.0f}" if abs(x) >= 100 else f"{x:.1f}")

def hlog(p):
    """HiGHS のログの木の表から、根の下界 (処理済みのノードが正の最初の行の BestBound) と最初の解の時刻。"""
    f = D / "logs" / f"{p}.log.gz"
    if not f.exists(): return {}
    out = {"rootbound": None, "first": None, "sols": []}
    for ln in bh.text(str(f)).splitlines():
        m = re.match(r"^ ([A-Za-z ]) +(\d+) +(\d+) +(\d+) +[0-9.]+% +(\S+) +(\S+) +.* ([0-9.]+)s$", ln)
        if not m: continue
        if m.group(6) not in ("inf", "-inf"):
            if out["first"] is None: out["first"] = float(m.group(7))
            try: out["sols"].append((float(m.group(7)), float(m.group(6))))
            except ValueError: pass
        if out["rootbound"] is None and int(m.group(2)) > 0 and m.group(5) not in ("inf", "-inf"):
            try: out["rootbound"] = float(m.group(5))
            except ValueError: pass
    return out

def stg(p, cfg):
    f = D / "logs" / f"{p}_{cfg}.log.gz"
    if not f.exists(): return None
    try:
        if cfg.startswith("def"):
            s = bh.ours(str(f)); tot = min(s["total"] or TL, TL)
            pre = s["premip"] + s["pre_in"]; lp = s["rootlp"] or 0.0; tree = s["tree"]
            return dict(s, T=tot, PRE=pre, LP=lp, ROOT=max(0.0, tot - pre - lp - tree), TREE=tree)
        s = bh.highs(str(f)); tot = min(s["total"] or TL, TL)
        pre = s["presolve"] or 0.0
        lp = s["rootlp"] if s["rootlp"] is not None else tot - pre
        tree = s["tree"] if s["rootend"] else 0.0
        return dict(s, T=tot, PRE=pre, LP=lp, ROOT=max(0.0, tot - pre - lp - tree), TREE=tree, **hlog(f"{p}_{cfg}"))
    except Exception as e:  # noqa: BLE001
        print(f"(段階の読み取りに失敗: {p} {cfg}: {e})", file=sys.stderr); return None

out_json = []
for th in ("t1", "t4"):
    probs = sorted(p for p in PICK if (p, f"def_{th}") in R and (p, f"highs_{th}") in R)
    print(f"\n# {th[1]} スレッド ({len(probs)} 問、どちらも行のある候補)\n")
    # 食い違い
    for p in probs:
        a, b = R[(p, f"def_{th}")], R[(p, f"highs_{th}")]
        if st(a) == "optimal" and st(b) == "optimal" and obj(a) is not None and obj(b) is not None and abs(obj(a) - obj(b)) > 1e-6 * max(1, abs(obj(a)), abs(obj(b))):
            print(f"!! 最適値の食い違い {p}: 当方 {obj(a)} HiGHS {obj(b)}")
        if {st(a), st(b)} == {"optimal", "infeasible"}: print(f"!! 最適と実行不能の衝突 {p}")
    lg = [math.log((t(R[(p, f"def_{th}")]) + SH) / (t(R[(p, f"highs_{th}")]) + SH)) for p in probs]
    if lg:
        m = sum(lg) / len(lg); se = (sum((x - m) ** 2 for x in lg) / max(1, len(lg) - 1) / len(lg)) ** 0.5
        print(f"候補の中のずらし幾何平均の比 当方/HiGHS {math.exp(m):.3f} [{math.exp(m - 1.96 * se):.3f}, {math.exp(m + 1.96 * se):.3f}]、"
              f"解けた数 当方 {sum(solved(R[(p, f'def_{th}')]) for p in probs)} / HiGHS {sum(solved(R[(p, f'highs_{th}')]) for p in probs)}")
    slow, honly, gapl, win = [], [], [], []
    for p in probs:
        a, b = R[(p, f"def_{th}")], R[(p, f"highs_{th}")]
        if solved(a) and solved(b):
            r = (t(a) + 1) / (t(b) + 1)
            if r >= 1.5: slow.append((p, r))
            elif r <= 1 / 1.5: win.append((p, f"{r:.2f}"))
        elif solved(b): honly.append(p)
        elif solved(a): win.append((p, "当方だけ解けた"))
        else:
            z = zs(p)
            if z is None:  # 既知の値がない: 2 回の目的値のうち下界 (上界) に近いほうを z* の代わりにする
                zz = [v for v in (obj(a), obj(b)) if v is not None]; bd = a["result"].get("bound")
                if not zz or not isinstance(bd, (int, float)): continue
                z = min(zz, key=lambda v: abs(v - bd))
            ga, gb = rgap(obj(a), z), rgap(obj(b), z)
            if ga >= 1.5 * gb and ga >= gb + 0.005: gapl.append((p, ga, gb))
            elif ga == gb == 1.0 and obj(a) is not None and obj(b) is not None and abs(obj(a) - z) >= 1.5 * abs(obj(b) - z) + 1e-9:
                gapl.append((p, abs(obj(a) - z), abs(obj(b) - z)))  # z* = 0 などで相対が 1 に張りつく: |z − z*| で比べる
    print(f"遅い (≥1.5 倍) {len(slow)}: " + ", ".join(f"{p} {r:.1f}" for p, r in sorted(slow, key=lambda x: -x[1])))
    print(f"HiGHS だけ解けた {len(honly)}: " + ", ".join(f"{p} ({t(R[(p, f'highs_{th}')]):.0f}s)" for p in honly))
    print(f"時間切れで主ギャップ負け {len(gapl)}: " + ", ".join(f"{p} {ga:.3g}/{gb:.3g}" for p, ga, gb in gapl))
    print(f"(候補の中で勝った {len(win)}: " + ", ".join(f"{p} {x}" for p, x in win) + ")")
    losers = [(p, "slow") for p, _ in slow] + [(p, "honly") for p in honly] + [(p, "gap") for p, _, _ in gapl]
    print(f"\n## {th[1]} スレッドの負けた回の段階の秒 (当方 / HiGHS、時間切れは 600)\n")
    print("| 問題 | 負け方 | 全体 | 前処理 | 根の LP | 根の残り | 木 | ノード | ms/ノード | 根の閉じ (当方/HiGHS) | 最初の解 s | 最適に届いた s | 終わりの上界 / 下界 (当方; HiGHS) | 前処理後 nnz | 最大 RSS MB | 型 |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for p, how in losers:
        a, b = R[(p, f"def_{th}")], R[(p, f"highs_{th}")]
        A, B = stg(p, f"def_{th}"), stg(p, f"highs_{th}")
        if A is None or B is None:
            print(f"| {p} | {how} | (ログなし) |"); continue
        z = zs(p)
        rca = rgap(a["result"].get("root_bound"), z) if z is not None and a["result"].get("root_bound") is not None else None
        rcb = rgap(B.get("rootbound"), z) if z is not None and B.get("rootbound") is not None else None
        fa = a["result"].get("first_solution_time"); fb = B.get("first")
        # 最適 (相対 1e-4) に届いた時刻: z* (なければ 2 回の終わりの目的値の良いほう) との相対の差が 1e-4 以下になった最初の時刻
        zr = z
        if zr is None:
            zz = [v for v in (obj(a), obj(b)) if v is not None]; bd = a["result"].get("bound")
            zr = min(zz, key=lambda v: abs(v - bd)) if zz and isinstance(bd, (int, float)) else None
        near = lambda v: zr is not None and abs(v - zr) <= 1e-4 * max(1.0, abs(zr))
        oa = next((tt for tt, v in a["result"].get("trace") or [] if near(v)), None)
        if oa is None and obj(a) is not None and near(obj(a)) and solved(a): oa = A["T"]
        ob = next((tt for tt, v in B.get("sols") or [] if near(v)), None)
        if ob is None and obj(b) is not None and near(obj(b)) and solved(b): ob = B["T"]
        na, nb_ = A["size"]["nnz"] if A.get("size") else None, B["size"]["nnz"] if B.get("size") else None
        ex = {"E": A["PRE"] - B["PRE"], "F": A["LP"] - B["LP"], "C": A["ROOT"] - B["ROOT"], "D": A["TREE"] - B["TREE"]}
        main = max(ex, key=ex.get)
        if ex[main] < max(5.0, 0.1 * A["T"]): main = "D"  # どの段階の差も小さい: 時間は木 (探索の効き) の差とみる
        tags = set()
        if obj(a) is None or (fa is not None and fb is not None and fa >= fb + 30 and fa >= 2 * fb) or (fa is None and fb is not None): tags.add("A")
        # 最適の解を見つけるのが遅く、その後すぐ終わる (時間の大半が良い解の待ち): A
        if ob is not None and (oa is None or (oa >= max(2 * ob, ob + 10) and oa >= 0.5 * A["T"])): tags.add("A")
        if rca is not None and rcb is not None and rca >= rcb + 0.005: tags.add("B")
        if na and nb_ and na >= 1.3 * nb_: tags.add("G")
        if (a["max_rss_mb"] or 0) >= max(4 * (b["max_rss_mb"] or 1), 4096) or (st(a) == "crash" and a["result"].get("returncode") == -9): tags.add("H")
        if "A" in tags and (how != "slow" or (oa is not None and oa >= 0.5 * A["T"])): main = "A"
        if how != "slow":
            if main == "A": pass
            elif "B" in tags and main in ("D", "C"): main = "B"
        typ = main + ("+" + "".join(sorted(tags - {main})) if tags - {main} else "")
        spn = lambda S: "—" if not S["nodes"] or S["nodes"] <= 1 or S["TREE"] <= 0 else f"{S['TREE'] / S['nodes'] * 1000:.0f}"
        fmt = lambda x: "—" if x is None else f"{x:.4g}"
        ta = f"{f1(A['T'])}{'' if solved(a) else '*'} / {f1(B['T'])}{'' if solved(b) else '*'}"
        print(f"| {p} | {how} | {ta} | {f1(A['PRE'])} / {f1(B['PRE'])} | {f1(A['LP'])} / {f1(B['LP'])} | {f1(A['ROOT'])} / {f1(B['ROOT'])} | {f1(A['TREE'])} / {f1(B['TREE'])} | "
              f"{A['nodes']} / {B['nodes']} | {spn(A)} / {spn(B)} | {fmt(rca)} / {fmt(rcb)} | {f1(fa)} / {f1(fb)} | {f1(oa)} / {f1(ob)} | {fmt(obj(a))} / {fmt(a['result'].get('bound'))}; {fmt(obj(b))} / {fmt(b['result'].get('bound'))} | "
              f"{na or '—'} / {nb_ or '—'} | {a['max_rss_mb']} / {b['max_rss_mb']} | {typ} |")
        out_json.append(dict(p=p, th=th, how=how, typ=typ, main=main, ex=ex, A={k: A[k] for k in ("T", "PRE", "LP", "ROOT", "TREE", "nodes", "cuts", "heur", "rest", "restarts")},
                             B={k: B[k] for k in ("T", "PRE", "LP", "ROOT", "TREE", "nodes")}, rca=rca, rcb=rcb, fa=fa, fb=fb, oa=oa, ob=ob, rss=[a["max_rss_mb"], b["max_rss_mb"]]))
    print("\n(* は時間切れ。負け方: slow = 遅い、honly = HiGHS だけ解けた、gap = 時間切れで主ギャップ負け。根の閉じ = 根の下界の z* からの相対の差。"
          "当方の「根の残り」の内訳 (カット・発見法・残り) は stages.json。)")
json.dump(out_json, open(D / "stages.json", "w"), ensure_ascii=False, indent=0, default=float)
# 型ごとの数
print("\n# 型ごとの数 (主な型、1T と 4T)\n")
for th in ("t1", "t4"):
    c = {}
    for o in out_json:
        if o["th"] == th: c[o["main"]] = c.get(o["main"], []) + [o["p"]]
    print(f"{th}: " + "; ".join(f"{k} {len(v)} ({', '.join(v)})" for k, v in sorted(c.items())))
# 型ごとの寄与: 負けた回の log((当方+10)/(HiGHS+10)) の和を候補の数で割り、その型の負けが HiGHS と並んだときに候補の比がどれだけ下がるか
print("\n# 型ごとの寄与 (その型の負けを HiGHS と同じにしたときの、候補の中のずらし幾何平均の比の掛け目と、解けるようになる問題の数)\n")
for th in ("t1", "t4"):
    n = sum(1 for p in PICK if (p, f"def_{th}") in R and (p, f"highs_{th}") in R)
    c = {}
    for o in out_json:
        if o["th"] != th: continue
        x = c.setdefault(o["main"], [0.0, 0, 0])
        x[0] += math.log((o["A"]["T"] + SH) / (o["B"]["T"] + SH)); x[1] += 1; x[2] += o["how"] == "honly"
    print(f"{th}: " + "; ".join(f"{k} {v[1]} 回 掛け目 {math.exp(-v[0] / n):.3f} 解ける +{v[2]}" for k, v in sorted(c.items(), key=lambda kv: -kv[1][0])))
