"""暫定解がない・遅い問題で、罰金の列を上げるだけで満たせる行の数え: python3 cover.py [問題...] → cover.jsonl
罰金の列の形は pentier.rs の pen_tiers (根の LP の前、cost_implied は除く) と同じ。
覆う = 罰金の列 (止める行がない) を全部上限まで上げれば、ほかの列がどんな値でも (境界の中で) 必ず満たされる行。
緩む = 罰金の列が入っているが、上げきっても必ずとは言えない行。等式は「罰金の列を境界の中で動かして吸える」ときに覆うと数える。"""
import json, sys
from pathlib import Path
import numpy as np, highspy
P = sys.argv[1:]; sys.argv[1:] = ["1"]
D = Path(__file__).resolve().parent; sys.path.insert(0, str(D.parents[1] / "gapnow_20261223/vbcount"))
import vbcount as V
LIST = """app1-2 bab2 bab6 cmflsp50-24-8-8 cryptanalysiskb128n5obj14 csched007 csched008 dano3_3 dano3_5 dws008-01 germanrr irish-electricity istanbul-no-cutoff neos-1354092
neos-2075418-temuka neos-3216931-puriri neos-3402454-bohle neos-3988577-wolgan neos-5093327-huahum neos-5104907-jarama neos-5114902-kasavu ns1644855 ns1952667 peg-solitaire-a3
physiciansched3-3 roi5alpha10n8 s250r10 supportcase19 rail01 rail02""".split()
def get(p, h_only=None):
    m, _ = V.fetch(p); h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(m)); L = h.getLp(); n, M = L.num_col_, L.num_row_; g = -1. if "Max" in str(L.sense_) else 1.
    c = g * np.array(L.col_cost_); lo, up, rl, ru = (np.array(x) for x in (L.col_lower_, L.col_upper_, L.row_lower_, L.row_upper_)); A = L.a_matrix_; s, I, W = np.array(A.start_), np.array(A.index_), np.array(A.value_); C = np.repeat(np.arange(n), np.diff(s))
    it = np.array([str(t).endswith("kInteger") for t in L.integrality_]) if len(L.integrality_) else np.zeros(n, bool)
    E = (rl == ru)[I]; b = lambda q: np.bincount(C[q], minlength=n); hurt = ~E & np.where(W > 0, np.isfinite(ru[I]), np.isfinite(rl[I])); rel = ~E & ~hurt
    q = (c > 0) & np.isfinite(lo) & (lo < up) & (b(hurt) == 0) & (b(E) <= 1) & (b(rel) + b(E) > 0)
    pe = q[C]; r = lambda x: np.bincount(I, x, minlength=M)
    big = 1e30; l0, u0 = np.where(np.isfinite(lo), lo, -big), np.where(np.isfinite(up), up, big)
    mn = np.where(W > 0, W * l0[C], W * u0[C]); mx = np.where(W > 0, W * u0[C], W * l0[C])     # 項の最小・最大
    omn, omx = r(np.where(pe, 0, mn)), r(np.where(pe, 0, mx))                                    # 罰金でない列だけの活動量の範囲
    ptop = r(np.where(pe, W * u0[C], 0)); pmn, pmx = r(np.where(pe, mn, 0)), r(np.where(pe, mx, 0))
    has = np.bincount(I[pe], minlength=M) > 0; eq = rl == ru; t = 1e-9
    red = (~np.isfinite(rl) | (omn + pmn >= rl - t)) & (~np.isfinite(ru) | (omx + pmx <= ru + t))   # 元から要らない行
    cov = np.where(eq, (omn + pmx >= rl - t) & (omx + pmn <= rl + t), (~np.isfinite(rl) | (omn + ptop >= rl - t)) & (~np.isfinite(ru) | (omx + ptop <= ru + t))) & has & ~red
    if h_only is not None: h_only.update(h=h, cov=cov, q=q)
    return dict(problem=p, n=n, m=M, 罰金=int(q.sum()), 整数=int((q & it).sum()), 上限なし=int((q & ~np.isfinite(up)).sum()), 段=len(np.unique(c[q])), 覆う=int(cov.sum()), 緩む=int((has & ~cov & ~red).sum()), 残り=int((~has & ~red).sum()), 等式の残り=int((eq & ~cov & ~red).sum()))
if __name__ == "__main__":
    with open(D / "cover.jsonl", "a") as f:
        for p in P or LIST:
            try: r = get(p)
            except Exception as e: r = dict(problem=p, err=repr(e)[:200])
            f.write(json.dumps(r, ensure_ascii=False) + "\n"); f.flush(); print(*[f"{k}={v}" if k != "problem" else v for k, v in r.items()], flush=True)
