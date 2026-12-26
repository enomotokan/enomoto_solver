"""Function: Model の変数の線形式。

Function の中身は疎な係数の dict ``{変数番号: 係数}`` と定数項だけ。Python 側は
制約行列や目的関数の行列を持たず、それらは Rust コアが持つ。Function は
``Model.set_objective`` / ``Model.add_constraint`` に渡されるまで、
1 行分 (または目的関数) を表すだけの情報を運ぶ。
"""

from __future__ import annotations

from numbers import Real
from typing import TYPE_CHECKING, Dict

if TYPE_CHECKING:
    from .model import Model
    from .constraint import Constraint

# スカラーとして受け付ける数値型 (bool は除外して扱う)
Number = Real

# 線型でない式を作ろうとしたときのエラーメッセージ
_NONLINEAR_MSG = (
    "{op} is not linear: enomoto_solver solves linear and mixed-integer linear problems only, so the objective and "
    "constraints must be linear expressions (sums of variables times numbers, plus a constant)"
)


def add_term(coeffs: Dict[int, float], j: int, c: float) -> None:
    """``coeffs[j]`` に ``c`` を足す。打ち消し合って丸めの残りだけになった係数は 0 にする。

    ``0.1*x + 0.2*x - 0.3*x`` の x の係数は浮動小数では 5.6e-17 になる。残すと ``5.6e-17*x <= 0`` が x を 0 に固定し、
    恒等的に成り立つはずの制約で最適解を失う (2026-12-26、analysis/viagg_20261226)。残りとみなすのは、和の大きさが足す前の 2 つの
    大きいほうの 1e-12 倍以下のときだけで、もともと小さい係数 (1 度しか現れないもの) はそのまま。"""
    old = coeffs.get(j)
    if old is None:
        coeffs[j] = c
        return
    v = old + c
    coeffs[j] = 0.0 if abs(v) <= 1e-12 * max(abs(old), abs(c)) else v


class Function:
    """線形式 ``sum(coeffs[j] * x_j) + constant``。

    ``+``, ``-``, スカラー倍 ``*``、数値での割り算 ``/`` で新しい Function を作り、``<=`` / ``>=`` / ``==`` で
    Constraint を作る。式どうしの積・式での割り算・べき乗 (二次以上の式) は TypeError。

    属性:
        model: この式が属する Model。
        coeffs: 変数番号 -> 係数 の dict。
        constant: 定数項 (float)。
    """

    __slots__ = ("model", "coeffs", "constant")

    def __init__(self, model: "Model", coeffs: Dict[int, float] | None = None, constant: float = 0.0):
        """式を作る。``coeffs`` は複製して保持する (省略時は空)。"""
        self.model = model
        self.coeffs: Dict[int, float] = dict(coeffs) if coeffs else {}
        self.constant = float(constant)

    # -- 補助関数 -----------------------------------------------------
    def _same_model(self, other: "Function") -> None:
        """``other`` が同じ Model に属していなければ ValueError。"""
        if self.model is not other.model:
            raise ValueError("cannot combine Function/Variable objects that belong to different Models")

    def _coerce(self, other) -> "Function | None":
        """``other`` を Function に変換する。Function ならそのまま (同じ Model か検査)、
        数値 (bool 以外) なら定数の Function、それ以外は None (演算子は NotImplemented を返す)。"""
        if isinstance(other, Function):
            self._same_model(other)
            return other
        if isinstance(other, Number) and not isinstance(other, bool):
            return Function(self.model, {}, float(other))
        return None

    def nonzero_terms(self):
        """係数が厳密に 0 でない ``(変数番号, 係数)`` の組のリスト (Rust コアへ渡す形)。"""
        return [(j, c) for j, c in self.coeffs.items() if c != 0.0]

    # -- 算術演算 ----------------------------------------------------
    def __add__(self, other):
        """``self + other`` (Function または数値)。"""
        rhs = self._coerce(other)
        if rhs is None:
            return NotImplemented
        coeffs = dict(self.coeffs)
        for j, c in rhs.coeffs.items():
            add_term(coeffs, j, c)
        return Function(self.model, coeffs, self.constant + rhs.constant)

    __radd__ = __add__

    def __iadd__(self, other):
        """``f += other``: ``f`` をその場で書き換える (項の数に比例する手間で済む。``f = f + other`` は
        毎回 ``f`` の項を複製するので、ループで足し込むと項の数の二乗の手間になる)。
        同じ Function を別の名前でも持っていれば、そちらも変わる。"""
        rhs = self._coerce(other)
        if rhs is None:
            return NotImplemented
        coeffs = self.coeffs
        for j, c in rhs.coeffs.items():
            add_term(coeffs, j, c)
        self.constant += rhs.constant
        return self

    def __isub__(self, other):
        """``f -= other``: ``f`` をその場で書き換える (``__iadd__`` と同じ)。"""
        rhs = self._coerce(other)
        if rhs is None:
            return NotImplemented
        coeffs = self.coeffs
        for j, c in rhs.coeffs.items():
            add_term(coeffs, j, -c)
        self.constant -= rhs.constant
        return self

    def __neg__(self):
        """``-self``。"""
        return Function(self.model, {j: -c for j, c in self.coeffs.items()}, -self.constant)

    def __sub__(self, other):
        """``self - other``。"""
        rhs = self._coerce(other)
        if rhs is None:
            return NotImplemented
        return self + (-rhs)

    def __rsub__(self, other):
        """``other - self``。"""
        rhs = self._coerce(other)
        if rhs is None:
            return NotImplemented
        return (-self) + rhs

    def __mul__(self, other):
        """スカラー倍 ``self * other`` (数値のみ)。式どうしの積は二次以上の式になるので TypeError。"""
        if isinstance(other, Function):
            raise TypeError(_NONLINEAR_MSG.format(op="product of two expressions (e.g. x * y)"))
        if not isinstance(other, Number) or isinstance(other, bool):
            return NotImplemented
        scalar = float(other)
        return Function(self.model, {j: c * scalar for j, c in self.coeffs.items()}, self.constant * scalar)

    __rmul__ = __mul__

    def __truediv__(self, other):
        """数値での割り算 ``self / other``。式で割ると線型でなくなるので TypeError。"""
        if isinstance(other, Function):
            raise TypeError(_NONLINEAR_MSG.format(op="division by an expression (e.g. x / y)"))
        if not isinstance(other, Number) or isinstance(other, bool):
            return NotImplemented
        return self * (1.0 / float(other))

    def __rtruediv__(self, other):
        """``other / self``: 式で割るので TypeError。"""
        raise TypeError(_NONLINEAR_MSG.format(op="division by an expression (e.g. 1 / x)"))

    def __pow__(self, other):
        """べき乗は線型でないので TypeError。"""
        raise TypeError(_NONLINEAR_MSG.format(op="power of an expression (e.g. x ** 2)"))

    def __rpow__(self, other):
        """``other ** self`` は線型でないので TypeError。"""
        raise TypeError(_NONLINEAR_MSG.format(op="power with an expression as the exponent (e.g. 2 ** x)"))

    # -- 比較演算: Constraint を作る ------------------------------------
    def __le__(self, other) -> "Constraint":
        """``self <= other`` の Constraint を作る。"""
        return self._make_constraint(other, "<=")

    def __ge__(self, other) -> "Constraint":
        """``self >= other`` の Constraint を作る。"""
        return self._make_constraint(other, ">=")

    def __eq__(self, other) -> "Constraint":  # type: ignore[override]
        """``self == other`` の Constraint を作る (値の等価比較ではない)。"""
        return self._make_constraint(other, "==")

    __hash__ = None  # __eq__ は制約を作るためのもので値の等価ではないので、ハッシュ不可にする

    def _make_constraint(self, other, sense: str) -> "Constraint":
        """``self  sense  other`` を ``coeffs . x  sense  rhs`` に正規化した Constraint を作る。"""
        from .constraint import Constraint

        rhs = self._coerce(other)
        if rhs is None:
            return NotImplemented
        diff = self - rhs  # diff.coeffs . x + diff.constant  {sense}  0
        coeffs = {j: c for j, c in diff.coeffs.items() if c != 0.0}
        return Constraint(self.model, coeffs, sense, -diff.constant)

    def __repr__(self) -> str:
        """``Function(1*x0 + 2*x1 + 3)`` のような表示用文字列。"""
        terms = " + ".join(f"{c:g}*x{j}" for j, c in sorted(self.coeffs.items()) if c != 0.0)
        terms = terms or "0"
        if self.constant:
            terms += f" + {self.constant:g}"
        return f"Function({terms})"


def quicksum(terms) -> "Function | float":
    """式・変数・数値の並び ``terms`` の和を、項の総数に比例する手間で作る。

        M.add_constraint(quicksum(w[i] * x[i] for i in range(n)) <= cap)

    組み込みの ``sum`` は途中の和を毎回複製するので、項が多いと項の数の二乗の手間になる
    (1 万項で約 0.5 秒、10 万項で約 50 秒)。``quicksum`` は 1 つの Function に足し込む。
    式が 1 つもなければ数値の和 (空なら 0.0) を返す。"""
    acc: "Function | None" = None
    const = 0.0
    for t in terms:
        if isinstance(t, Function):
            if acc is None:
                acc = Function(t.model, t.coeffs, t.constant)
            else:
                acc += t
        elif isinstance(t, Number) and not isinstance(t, bool):
            const += float(t)
        else:
            raise TypeError(f"quicksum expects Functions, Variables or numbers, got {type(t).__name__}")
    if acc is None:
        return const
    acc.constant += const
    return acc
