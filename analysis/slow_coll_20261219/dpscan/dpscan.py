#!/usr/bin/env python3
# 1 行の部分和 DP (案 A) が当たる問題を数える。使い方: dpscan.py sets.json out.jsonl
# 各行: 2 辺とも有限 (等式を含む)、列は全部整数で幅 (上限 - 下限) <= KMAX、係数は整数 (分母 <= 1e4 の有理数なら払う)。
# 列を 0 始まりにずらし、負の係数の列は裏返して a_j > 0、y_j in [0, u_j]、L <= sum a_j y_j <= U にする。
# 表の大きさ cells = (列数) x (U + 1)。CELLS_MAX 以下なら DP で実行不能を見る。列の固定は FIX_MAX 以下で見る
# (前向きの到達集合と、後ろ向きの到達集合を裏返して幅 W = U - L だけ広げたものの AND)。
# 伝播 (ほかの列の最小・最大の活動) で出る固定は数えず、DP でだけ出る固定を数える。
import sys, json, os, math, signal, time, urllib.request, gzip, shutil
from fractions import Fraction
import numpy as np
import highspy

KMAX = 20
CELLS_MAX = 2e9
FIX_MAX = 3e8
PER_PROB = 120
CACHE = "/home/user/enomoto_solver/.miplib_cache"
DL = "/tmp/claude-0/s/614882342025/scratchpad/dpdl"


class TO(Exception):
    pass


def alarm(*_):
    raise TO()


def fetch(name):
    p = f"{CACHE}/{name}.mps"
    if os.path.exists(p):
        return p, False
    os.makedirs(DL, exist_ok=True)
    g = f"{DL}/{name}.mps.gz"
    if not os.path.exists(g):
        with urllib.request.urlopen(f"https://miplib.zib.de/WebData/instances/{name}.mps.gz", timeout=300) as r, open(g + ".part", "wb") as f:
            shutil.copyfileobj(r, f)
        os.rename(g + ".part", g)
    return g, True


def intify(coefs, lo, up):
    """係数を整数に払う。払えなければ None"""
    m = 1
    for a in coefs:
        fr = Fraction(a).limit_denominator(10000)
        if abs(float(fr) - a) > 1e-9 * max(1, abs(a)):
            return None
        m = m * fr.denominator // math.gcd(m, fr.denominator)
        if m > 10**6:
            return None
    ia = [int(round(a * m)) for a in coefs]
    L = math.ceil(lo * m - 1e-6)
    U = math.floor(up * m + 1e-6)
    return ia, L, U


def scan_row(items, lo, up):
    """items: [(a_int, u)] (a > 0 に直したもの)。返り値: dict"""
    S = sum(a * u for a, u in items)
    L, U = lo, up
    if U < 0 or L > S:
        return {"kind": "trivial_infeasible"}
    L = max(L, 0)
    U = min(U, S)
    if L == 0 and U == S:
        return {"kind": "redundant"}
    n = len(items)
    cells = n * (U + 1)
    r = {"kind": "cand", "n": n, "U": U, "W": U - L, "cells": cells}
    if cells > CELLS_MAX:
        r["kind"] = "too_big"
        return r
    mask = (1 << (U + 1)) - 1
    fw = [1]
    cur = 1
    for a, u in items:
        nxt = cur
        for v in range(1, u + 1):
            nxt |= (cur << (v * a))
        cur = nxt & mask
        fw.append(cur)
    win = cur >> L
    r["infeasible"] = (win == 0)
    if r["infeasible"] or cells > FIX_MAX:
        r["fix_checked"] = False
        return r
    # 後ろ向き: 裏返した到達集合 (位置 p = U - t)
    W = U - L
    rb = 1 << U
    rbs = [None] * (n + 1)
    rbs[n] = rb
    for k in range(n - 1, -1, -1):
        a, u = items[k]
        nxt = rb
        for v in range(1, u + 1):
            nxt |= (rb >> (v * a))
        rb = nxt
        rbs[k] = rb
    dp_fix = 0
    prop_fix = 0
    for k, (a, u) in enumerate(items):
        # 幅 W だけ広げる: RD = OR_{w=0..W} (RB >> w)
        rd = rbs[k + 1]
        span = 1
        while span * 2 <= W + 1:
            rd |= rd >> span
            span *= 2
        if span < W + 1:
            rd |= rd >> (W + 1 - span)
        others_max = S - a * u
        for v in range(u + 1):
            ok = (fw[k] & (rd >> (v * a))) != 0
            if not ok:
                # 伝播で出るか: ほかの列の活動は [0, others_max]
                if v * a > U or v * a + others_max < L:
                    prop_fix += 1
                else:
                    dp_fix += 1
    r["fix_checked"] = True
    r["dp_fix"] = dp_fix
    r["prop_fix"] = prop_fix
    return r


def scan(path):
    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    if h.readModel(path) != highspy.HighsStatus.kOk:
        return {"error": "read"}
    lp = h.getLp()
    n, m = lp.num_col_, lp.num_row_
    integ = np.array([int(x) for x in lp.integrality_]) if len(lp.integrality_) else np.zeros(n, int)
    lb = np.array(lp.col_lower_)
    ub = np.array(lp.col_upper_)
    rl = np.array(lp.row_lower_)
    ru = np.array(lp.row_upper_)
    A = lp.a_matrix_
    st = np.array(A.start_)
    ix = np.array(A.index_)
    vv = np.array(A.value_)
    smallint = (integ > 0) & np.isfinite(lb) & np.isfinite(ub) & (ub - lb <= KMAX)
    # 2 辺とも有限の行だけ
    two = np.isfinite(rl) & np.isfinite(ru)
    rows = {}
    for j in range(n):
        for k in range(st[j], st[j + 1]):
            i = ix[k]
            if two[i]:
                rows.setdefault(i, []).append((j, vv[k]))
    out = {"m": m, "n": n, "two_sided": int(two.sum()), "cand": 0, "too_big": 0, "realistic": 0, "infeasible_rows": 0,
           "fix_checked": 0, "rows_dp_fix": 0, "dp_fix": 0, "prop_fix": 0, "eq_cand": 0, "maxW": 0, "notes": []}
    for i, terms in rows.items():
        if not all(smallint[j] for j, _ in terms):
            continue
        res = intify([a for _, a in terms], rl[i], ru[i])
        if res is None:
            continue
        ia, L, U = res
        items = []
        for (j, _), a in zip(terms, ia):
            u = int(round(ub[j] - lb[j]))
            l0 = int(round(lb[j]))
            # x = l0 + y
            L -= a * l0
            U -= a * l0
            if a < 0:
                # y' = u - y: a y = a u - a y' -> 係数 -a > 0、右辺から a u を引く
                L -= a * u
                U -= a * u
                a = -a
            if a != 0 and u > 0:
                items.append((a, u))
        if not items:
            continue
        r = scan_row(items, L, U)
        if r["kind"] == "trivial_infeasible":
            out["notes"].append(f"row {i} trivially infeasible by bounds")
            out["infeasible_rows"] += 1
            continue
        if r["kind"] == "redundant":
            continue
        out["cand"] += 1
        if rl[i] == ru[i]:
            out["eq_cand"] += 1
        out["maxW"] = max(out["maxW"], r["W"])
        if r["kind"] == "too_big":
            out["too_big"] += 1
            continue
        out["realistic"] += 1
        if r.get("infeasible"):
            out["infeasible_rows"] += 1
        if r.get("fix_checked"):
            out["fix_checked"] += 1
            out["dp_fix"] += r["dp_fix"]
            out["prop_fix"] += r["prop_fix"]
            if r["dp_fix"] > 0:
                out["rows_dp_fix"] += 1
    return out


def main():
    sets = json.load(open(sys.argv[1]))
    outp = sys.argv[2]
    done = set()
    if os.path.exists(outp):
        done = {json.loads(l)["problem"] for l in open(outp)}
    names = sorted(set(sets["coll"]) | set(sets["rel240"]) | set(sets["p58"]))
    signal.signal(signal.SIGALRM, alarm)
    for p in names:
        if p in done:
            continue
        t0 = time.time()
        rec = {"problem": p, "sets": [k for k in ("coll", "rel240", "p58") if p in sets[k]]}
        try:
            path, tmp = fetch(p)
        except Exception as e:
            rec["error"] = f"fetch {e}"[:200]
            path, tmp = None, False
        if path:
            signal.alarm(PER_PROB)
            try:
                rec.update(scan(path))
            except TO:
                rec["error"] = "timeout"
            except Exception as e:
                rec["error"] = f"{type(e).__name__} {e}"[:200]
            finally:
                signal.alarm(0)
            if tmp:
                os.remove(path)
        rec["secs"] = round(time.time() - t0, 1)
        with open(outp, "a") as f:
            f.write(json.dumps(rec) + "\n")
        print(p, {k: rec.get(k) for k in ("cand", "realistic", "infeasible_rows", "rows_dp_fix", "dp_fix", "error", "secs")}, flush=True)


if __name__ == "__main__":
    main()
