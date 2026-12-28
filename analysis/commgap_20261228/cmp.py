"""41 問の測り直し (res_cg.jsonl: 版 92308572d2、4T・600 秒・種 1、mip_rel_gap 1e-4) と、
rel240f の def_t4 (版 6e171bfd5、4T・600 秒・種 1、mip_rel_gap 0) を並べる (HEAD5 の依頼 0)。
python analysis/commgap_20261228/cmp.py > analysis/commgap_20261228/cmp.txt
- 終わりの gap = |暫定解 − 下界| / max(|暫定解|, 1e-9) (rel_gap の判定と同じ向き。暫定解なしは -)。
- 主ずれ・双ずれは list.py と同じ (最適値との相対の差、最適が 0 なら差そのもの)。
- 新しく解けた問題の分け方 (種 1 本ずつなので揺れは他の記録で見る):
  揺れ: 過去の 4T 既定の記録 (下の「過去」) で 2 割以上解けている。
  許し: 新の終わりの gap が 1e-9 より大きく、旧の 600 秒の終わりの gap が 2e-4 以下 (旧も許しの近くまで来ていた)。
  改善+許し: 新の終わりの gap が 1e-9 より大きいが、旧は遠かった (下界か解が新で大きく進み、許しで止まった)。
  改善: 新の終わりの gap が 1e-9 以下 (許しなしでも同じ所で止まる)。
- 過去: analysis/*_202612*/ の 4T・既定 (cfg が def で始まる、または ours)・600 秒以上・rel_gap 指定なしの記録で、解けた回数/回数。
  過去にも何度か解けていれば揺れとみる。"""
import contextlib, glob, io, json, math, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
sys.path.insert(0, str(D))
with contextlib.redirect_stdout(io.StringIO()):
    import list as L  # noqa: E402  (list.py の読み込みを使い回す。表の出力は捨てる)
sys.path.pop(0)

def num(v): return v if isinstance(v, (int, float)) and math.isfinite(v) and abs(v) < 1e19 else None
def gaps(x, p):
    s = L.SOLU.get(p, {}); opt = s.get("value") if s.get("kind") == "opt" else None
    obj, bd = num(x.get("objective")), num(x.get("bound"))
    sc = (abs(opt) if abs(opt) > 1e-9 else 1.0) if opt is not None else None
    pg = abs(obj - opt) / sc if (obj is not None and opt is not None) else None
    dg = abs(opt - bd) / sc if (bd is not None and opt is not None) else None
    eg = abs(obj - bd) / max(abs(obj), 1e-9) if (obj is not None and bd is not None) else None
    return pg, dg, eg
def ok(x): return str(x.get("status")).lower() in ("optimal", "infeasible")
f = lambda v, w, fmt: (fmt % v).rjust(w) if v is not None else "-".rjust(w)

HIST = defaultdict(lambda: [0, 0])
for fn in sorted(glob.glob(str(D.parent / "*_202612*/*.jsonl"))):
    if "commgap" in fn: continue
    for l in open(fn):
        try: r = json.loads(l)
        except Exception: continue
        if not isinstance(r, dict) or not isinstance(r.get("result"), dict): continue
        cfg = str(r.get("cfg") or r.get("tag") or ""); th = r.get("threads") or (4 if cfg.endswith("t4") else None)
        if th != 4 or not (cfg.startswith("def") or cfg == "ours") or (r.get("tl") or 600) < 600: continue
        if (r.get("env") or {}).get("ENOMOTO_MIP_REL_GAP"): continue
        h = HIST[r.get("problem")]; h[1] += 1; h[0] += ok(r["result"])
NEW = {}
for l in open(D / "res_cg.jsonl"):
    if l.strip(): r = json.loads(l); NEW[r["problem"]] = r
print(f"測り直し {len(NEW)} 問 (版 {sorted({r['src'] for r in NEW.values()})}, rel_gap 1e-4) と rel240f def_t4 (版 6e171bfd5, rel_gap 0)")
print(f"{'問題':28s} {'旧状態':>6s} {'旧秒':>5s} {'旧主ずれ':>9s} {'旧双ずれ':>9s} {'旧終gap':>9s} | {'新状態':>6s} {'新秒':>5s} {'新主ずれ':>9s} {'新双ずれ':>9s} {'新終gap':>9s} {'過去':>6s} 分け")
for p in L.out:
    o = L.F[(p, "def_t4")]["result"]; n = NEW.get(p)
    opg, odg, oeg = gaps(o, p)
    if n is None:
        print(f"{p:28s} (未測)"); continue
    x = n["result"]; npg, ndg, neg = gaps(x, p)
    if ok(x):
        hs, hn = HIST[p]
        if hn and hs / hn >= 0.2: k = "揺れ"
        elif neg is not None and neg > 1e-9: k = "許し" if (oeg is not None and oeg <= 2e-4) else "改善+許し"
        else: k = "改善"
    else:
        k = ""
    sh = lambda s: {"optimal": "opt", "infeasible": "inf", "time_limit": "TL"}.get(str(s).lower(), str(s))
    print(f"{p:28s} {sh(L.st(L.F[(p,'def_t4')])):>6s} {o['time']:5.0f} {f(opg,9,'%.2e')} {f(odg,9,'%.2e')} {f(oeg,9,'%.2e')} | "
          f"{sh(x.get('status')):>6s} {x['time']:5.0f} {f(npg,9,'%.2e')} {f(ndg,9,'%.2e')} {f(neg,9,'%.2e')} {"%d/%d" % tuple(HIST[p]):>6s} {k}")
