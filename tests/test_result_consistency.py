"""返る x・目的値・下界・状態のつじつまの確かめ (analysis/widecheck_20261222、HEAD5 の依頼 2026-12-22)。

返す目的値は返す解の c^T x (ENOMOTO_MIP_RAWOBJ、漏れの見積りを足さない) にしたので、Python の API から
最大化・定数項あり・整数目的・連続だけ・実行不能・非有界・解だけ見つかって上限で止まる、の小さな問題で、
- 目的値が、返った各変数の値で計算した c^T x + 定数 と一致する、
- 下界 (最大化なら上界) の向きが正しく、上限で止まっても解の値を越えない (最適なら等しい)、
- 解のない状態では目的値も変数の値も返らない、
を 1 スレッドと 4 スレッドで確かめる。
"""

import math
import random

import pytest

from enomoto_solver import Model

THREADS = [1, 4]


def _rel(a, b):
    return abs(a - b) / max(1.0, abs(a), abs(b))


def check(sol, coefs, const, sense, mip=True):
    """解のある状態なら、目的値 = Σ c_j x_j + 定数、限界の向きと大きさを確かめる。"""
    if sol.objective is None:
        return
    val = const + sum(c * v.value for v, c in coefs)
    assert _rel(sol.objective, val) <= 1e-9, (sol.objective, val)
    if not mip:
        return
    assert sol.best_bound is not None
    tol = 1e-9 * max(1.0, abs(sol.objective))
    if sense == "minimize":
        assert sol.best_bound <= sol.objective + tol, (sol.best_bound, sol.objective)
    else:
        assert sol.best_bound >= sol.objective - tol, (sol.best_bound, sol.objective)
    if sol.status == "optimal":
        assert _rel(sol.best_bound, sol.objective) <= 1e-9, (sol.best_bound, sol.objective)


@pytest.mark.parametrize("threads", THREADS)
def test_maximize_with_constant_binary(threads):
    M = Model()
    a, b, c = (M.add_variable(int, 0, 1) for _ in range(3))
    coefs = [(a, 5.0), (b, 4.0), (c, 3.0)]
    M.set_objective(5 * a + 4 * b + 3 * c + 7, sense="maximize")
    M.add_constraint(2 * a + 3 * b + c <= 5)
    sol = M.solve(threads=threads, log=False)
    assert sol.status == "optimal"
    assert sol.objective == pytest.approx(16.0)  # a = b = 1 (重み 5): 5 + 4 + 7。3 つとも入れると重み 6 > 5
    check(sol, coefs, 7.0, "maximize")


@pytest.mark.parametrize("threads", THREADS)
def test_minimize_integer_objective_with_negative_constant(threads):
    M = Model()
    x = M.add_variable(int, 0, 10)
    y = M.add_variable(int, 0, 10)
    M.set_objective(3 * x + 2 * y - 10)
    M.add_constraint(x + y >= 4.5)
    M.add_constraint(x - y <= 1)
    sol = M.solve(threads=threads, log=False)
    assert sol.status == "optimal"
    assert sol.objective == pytest.approx(0.0)  # x = 0, y = 5
    check(sol, [(x, 3.0), (y, 2.0)], -10.0, "minimize")


@pytest.mark.parametrize("threads", THREADS)
@pytest.mark.parametrize("sense", ["minimize", "maximize"])
def test_mixed_continuous_objective(threads, sense):
    M = Model()
    x = M.add_variable(int, 0, 5)
    y = M.add_variable(float, 0, 0.5)
    z = M.add_variable(float, -1, 1)
    sg = 1 if sense == "minimize" else -1
    coefs = [(x, sg * 1.0), (y, sg * 0.3), (z, sg * -0.7)]
    M.set_objective(sg * (x + 0.3 * y - 0.7 * z) + 1.25, sense=sense)
    M.add_constraint(x + y >= 2.7)
    M.add_constraint(x + z <= 3.2)
    sol = M.solve(threads=threads, log=False)
    assert sol.status == "optimal"
    check(sol, coefs, 1.25, sense)


@pytest.mark.parametrize("sense", ["minimize", "maximize"])
def test_continuous_only(sense):
    M = Model()
    x = M.add_variable(float, 0, 4)
    y = M.add_variable(float, -2, 3)
    sg = 1 if sense == "minimize" else -1
    M.set_objective(sg * (2 * x - y) + 0.5, sense=sense)
    M.add_constraint(x + y >= 1.5)
    M.add_constraint(x - 2 * y <= 2)
    sol = M.solve(log=False)
    assert sol.status == "optimal"
    check(sol, [(x, sg * 2.0), (y, sg * -1.0)], 0.5, sense, mip=False)


@pytest.mark.parametrize("threads", THREADS)
def test_infeasible_mip_returns_no_values(threads):
    M = Model()
    x = M.add_variable(int, 0, 10)
    y = M.add_variable(int, 0, 10)
    M.set_objective(x + y)
    M.add_constraint(2 * x + 2 * y == 5)
    sol = M.solve(threads=threads, log=False)
    assert sol.status == "infeasible"
    assert sol.objective is None
    with pytest.raises(RuntimeError):
        x.value


@pytest.mark.parametrize("threads", THREADS)
def test_unbounded_mip_returns_no_objective(threads):
    M = Model()
    x = M.add_variable(int, 0, math.inf)
    y = M.add_variable(float, 0, math.inf)
    M.set_objective(x + y, sense="maximize")
    M.add_constraint(x - y <= 3)
    sol = M.solve(threads=threads, log=False, distinguish_infeasible_unbounded=True)
    assert sol.status == "unbounded"
    assert sol.objective is None


def _mdknap(sense, seed=5, m=10, n=150):
    """多次元のナップサック (0-1、10 行・150 列)。解はすぐ見つかるが、根では閉じない (上限で止まる)。
    最大化なら Σ p x、最小化ならその符号を変えたもの、どちらも定数項 0.75。
    (markshare の型は格子の解き方 HNFPRE_LAT で根の前に解けてしまい、上限で止まらないので使わない)"""
    rng = random.Random(seed)
    M = Model()
    x = [M.add_variable(int, 0, 1) for _ in range(n)]
    p = [rng.randint(10, 100) for _ in range(n)]
    for _ in range(m):
        w = [rng.randint(5, 60) for _ in range(n)]
        M.add_constraint(sum(w[j] * x[j] for j in range(n)) <= sum(w) // 3)
    sg = 1 if sense == "maximize" else -1
    coefs = [(x[j], sg * p[j]) for j in range(n)]
    M.set_objective(sg * sum(p[j] * x[j] for j in range(n)) + 0.75, sense=sense)
    return M, coefs


@pytest.mark.parametrize("threads", THREADS)
@pytest.mark.parametrize("sense", ["minimize", "maximize"])
@pytest.mark.parametrize("limit", ["time", "node"])
def test_stopped_by_limit_with_a_solution(threads, sense, limit):
    M, coefs = _mdknap(sense)
    kw = {"time_limit": 0.5} if limit == "time" else {"node_limit": 3}
    sol = M.solve(threads=threads, log=False, **kw)
    # 1 スレッドのノード数の上限は決定的に上限で止まる (時間の上限は台の速さによっては解けうる)
    if limit == "node" and threads == 1:
        assert sol.status == "node_limit", sol.status
    assert sol.status in ("optimal", "time_limit", "node_limit"), sol.status
    assert sol.objective is not None
    check(sol, coefs, 0.75, sense)
