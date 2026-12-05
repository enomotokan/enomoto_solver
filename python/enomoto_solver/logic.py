"""論理の制約 (0-1 変数の節・含意・高々 1 つなど) を 1 次の行に直す。

    M = Model()
    a = M.add_variable(int, 0, 1)
    b = M.add_variable(int, 0, 1)
    c = M.add_variable(int, 0, 1)
    M.add_or(a, ~b, c)          # a ∨ ¬b ∨ c      ->  a + (1 - b) + c >= 1
    M.add_implies(a, b)         # a ⇒ b           ->  (1 - a) + b >= 1
    M.add_at_most_one(a, b, c)  # 高々 1 つが真    ->  a + b + c <= 1

文字 (リテラル) は 0-1 変数 ``x`` (真 = 1) か、その否定 ``~x`` (真 = ``x`` が 0)。
否定の文字は ``1 - x`` として行に入る。ソルバーの中 (Rust) には普通の 1 次の制約として渡るので、
前処理と LCG の論理の見方 (LogicView) が、節・高々 1 つの行として見つけて使う。

0-1 変数とは、整数変数で境界が [0, 1] に収まるもの (固定された [0, 0]・[1, 1] も含む)。
連続変数や、境界が [0, 1] からはみ出す整数変数を文字にすると ValueError。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Dict, Iterable, List, Tuple

if TYPE_CHECKING:
    from .model import Model
    from .variable import Variable


class Literal:
    """0-1 変数 ``var`` の文字。``negated`` なら否定 (``var`` が 0 のとき真)。

    ``~x`` (``Variable.__invert__``) で否定の文字を作る。``~~x`` は ``x`` と同じ文字。
    """

    __slots__ = ("var", "negated")

    def __init__(self, var: "Variable", negated: bool):
        """文字を作る。``var`` が 0-1 変数でなければ ValueError。"""
        _check_binary(var)
        self.var = var
        self.negated = bool(negated)

    def __invert__(self) -> "Literal":
        """否定の文字 (``~(~x)`` は ``x`` の文字)。"""
        return Literal(self.var, not self.negated)

    def __repr__(self) -> str:
        """``~x0`` / ``x0`` のような表示用文字列。"""
        return ("~" if self.negated else "") + self.var.name


def _check_binary(var) -> None:
    """``var`` が 0-1 変数 (整数で境界が [0, 1] の中) でなければ ValueError。"""
    from .variable import Variable

    if not isinstance(var, Variable):
        raise TypeError(f"a logical literal must be a 0-1 Variable or its negation ~x, got {type(var).__name__}")
    if var.vtype != "integer":
        raise ValueError(f"logical constraints take 0-1 variables only; {var.name} is {var.vtype} (use M.add_variable(int, 0, 1))")
    if not (var.lb >= 0.0 and var.ub <= 1.0):
        raise ValueError(f"logical constraints take 0-1 variables only; {var.name} has bounds [{var.lb:g}, {var.ub:g}] outside [0, 1]")


def literal_of(x) -> Literal:
    """``x`` (0-1 変数または文字) を文字にする。"""
    if isinstance(x, Literal):
        return x
    return Literal(x, False)


def literals(model: "Model", items: Iterable, what: str) -> List[Literal]:
    """文字の並びを確かめて、重複を除いた文字のリストにする (最初に出た順)。空なら ValueError。
    ほかの Model の変数なら ValueError。"""
    out: List[Literal] = []
    seen = set()
    for x in items:
        lit = literal_of(x)
        if lit.var.model is not model:
            raise ValueError(f"{what}: variable {lit.var.name} belongs to another Model")
        key = (lit.var.index, lit.negated)
        if key not in seen:
            seen.add(key)
            out.append(lit)
    if not out:
        raise ValueError(f"{what} needs at least one literal")
    return out


def linear_sum(lits: Iterable[Literal]) -> Tuple[Dict[int, float], float]:
    """文字の和を 1 次式 (係数の dict と定数) にする。否定の文字 ``~x`` は ``1 - x``。"""
    coeffs: Dict[int, float] = {}
    const = 0.0
    for lit in lits:
        j = lit.var.index
        if lit.negated:
            const += 1.0
            coeffs[j] = coeffs.get(j, 0.0) - 1.0
        else:
            coeffs[j] = coeffs.get(j, 0.0) + 1.0
    return {j: c for j, c in coeffs.items() if c != 0.0}, const
