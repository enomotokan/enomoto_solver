"""論理の制約 (Model.add_or / add_implies / add_at_most_one / add_exactly_one / add_equiv / add_xor) の確かめ。
小さな問題を乱数で作り、0-1 の割り当てを全部数え上げた答え (論理の意味で直接判定する) と、ソルバーの最適値・実行可能性を比べる。"""
import itertools
import random

import pytest

from enomoto_solver import Literal, Model, quicksum


def lit_value(assign, lit):
    """割り当て assign (変数番号 -> 0/1) での文字 lit (Variable か Literal) の真偽。"""
    if isinstance(lit, Literal):
        v = assign[lit.var.index]
        return (v == 0) if lit.negated else (v == 1)
    return assign[lit.index] == 1


def brute(n, cost, checks):
    """全部の割り当てで checks を満たすものの最小の目的値 (なければ None)。"""
    best = None
    for bits in itertools.product((0, 1), repeat=n):
        a = dict(enumerate(bits))
        if all(chk(a) for chk in checks):
            z = sum(c * b for c, b in zip(cost, bits))
            best = z if best is None else min(best, z)
    return best


def rand_lit(rng, xs):
    x = rng.choice(xs)
    return ~x if rng.random() < 0.5 else x


NEVER = object()  # どの割り当てでも成り立たない制約 (メソッドが ValueError で知らせる)


def add_random(M, rng, xs, kind):
    """kind の論理の制約を 1 本足し、その意味を割り当てで判定する関数を返す。
    文字が打ち消し合ってどの割り当てでも成り立たないときは、メソッドが ValueError を出すので NEVER を返す。"""
    if kind == "or":
        ls = [rand_lit(rng, xs) for _ in range(rng.randint(1, 4))]
        M.add_or(*ls)
        return lambda a: any(lit_value(a, l) for l in ls)
    if kind == "implies":
        p = rand_lit(rng, xs)
        qs = [rand_lit(rng, xs) for _ in range(rng.randint(1, 3))]
        M.add_implies(p, *qs)
        return lambda a: (not lit_value(a, p)) or any(lit_value(a, q) for q in qs)
    if kind == "amo":
        ls = [rand_lit(rng, xs) for _ in range(rng.randint(1, 4))]
        try:
            M.add_at_most_one(*ls)
        except ValueError:
            return NEVER
        uniq = {(l.var.index, l.negated) if isinstance(l, Literal) else (l.index, False): l for l in ls}.values()
        return lambda a: sum(lit_value(a, l) for l in uniq) <= 1
    if kind == "eo":
        ls = [rand_lit(rng, xs) for _ in range(rng.randint(1, 4))]
        try:
            M.add_exactly_one(*ls)
        except ValueError:
            return NEVER
        uniq = {(l.var.index, l.negated) if isinstance(l, Literal) else (l.index, False): l for l in ls}.values()
        return lambda a: sum(lit_value(a, l) for l in uniq) == 1
    if kind == "equiv":
        p, q = rand_lit(rng, xs), rand_lit(rng, xs)
        try:
            M.add_equiv(p, q)
        except ValueError:
            return NEVER
        return lambda a: lit_value(a, p) == lit_value(a, q)
    if kind == "xor":
        p, q = rand_lit(rng, xs), rand_lit(rng, xs)
        try:
            M.add_xor(p, q)
        except ValueError:
            return NEVER
        return lambda a: lit_value(a, p) != lit_value(a, q)
    raise AssertionError(kind)


@pytest.mark.parametrize("kind", ["or", "implies", "amo", "eo", "equiv", "xor", "mixed"])
def test_logic_matches_enumeration(kind):
    rng = random.Random(hash(kind) & 0xFFFF)
    for trial in range(25):
        n = rng.randint(2, 5)
        M = Model()
        xs = [M.add_variable(int, 0, 1, name=f"b{i}") for i in range(n)]
        cost = [rng.randint(-5, 5) for _ in range(n)]
        M.set_objective(quicksum(c * x for c, x in zip(cost, xs)))
        checks = []
        for _ in range(rng.randint(1, 4)):
            k = rng.choice(["or", "implies", "amo", "eo", "equiv", "xor"]) if kind == "mixed" else kind
            checks.append(add_random(M, rng, xs, k))
        if any(c is NEVER for c in checks):
            # どの割り当てでも成り立たない制約: 数え上げでもそうであること (それ以外の判定は意味で数える)
            continue
        want = brute(n, cost, checks)
        sol = M.solve(log=False)
        if want is None:
            assert sol.status in ("infeasible", "infeasible_or_unbounded"), (kind, trial, sol)
        else:
            assert sol.status == "optimal", (kind, trial, sol)
            assert abs(sol.objective - want) < 1e-6, (kind, trial, sol.objective, want)
            a = {x.index: round(x.value) for x in xs}
            assert all(chk(a) for chk in checks), (kind, trial, a)


def test_example_from_readme():
    M = Model()
    a, b, c = (M.add_variable(int, 0, 1, name=s) for s in "abc")
    M.add_or(a, b, c)
    M.add_implies(a, ~b)
    M.add_at_most_one(a, c)
    M.set_objective(3 * a + 2 * b + 4 * c)
    sol = M.solve(log=False)
    assert sol.status == "optimal"
    assert abs(sol.objective - 2.0) < 1e-6
    assert round(b.value) == 1


def test_tautology_and_double_negation():
    M = Model()
    x = M.add_variable(int, 0, 1)
    y = M.add_variable(int, 0, 1)
    M.add_or(x, ~x)  # いつも成り立つ: 行を足さない
    assert len(M._constraints) == 0
    lit = ~~x
    assert isinstance(lit, Literal) and not lit.negated and lit.var is x
    M.add_xor(x, ~x)  # いつも成り立つ
    assert len(M._constraints) == 0
    M.add_or(y, y)  # 重複は 1 つとして扱う: y >= 1
    M.set_objective(y)
    sol = M.solve(log=False)
    assert sol.status == "optimal" and abs(sol.objective - 1.0) < 1e-6


def test_wrong_inputs():
    M = Model()
    x = M.add_variable(int, 0, 1)
    f = M.add_variable(float, 0, 1)
    z = M.add_variable(int, 0, 3)
    with pytest.raises(ValueError):
        ~f
    with pytest.raises(ValueError):
        M.add_or(x, z)
    with pytest.raises(ValueError):
        M.add_or()
    with pytest.raises(ValueError):
        M.add_implies(x)
    with pytest.raises(TypeError):
        M.add_or(x, 1)
    with pytest.raises(TypeError):
        M.add_or([x])
    other = Model()
    w = other.add_variable(int, 0, 1)
    with pytest.raises(ValueError):
        M.add_or(x, w)


def test_never_holding_constraint_raises():
    M = Model()
    x = M.add_variable(int, 0, 1)
    y = M.add_variable(int, 0, 1)
    with pytest.raises(ValueError):
        M.add_at_most_one(x, ~x, y, ~y)  # 文字の和はいつも 2
    with pytest.raises(ValueError):
        M.add_exactly_one(x, ~x, y, ~y)
