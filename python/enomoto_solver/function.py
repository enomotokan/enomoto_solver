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


# 丸めの単位 2^-53 (倍精度の 1 回の計算で生じる相対誤差の上限)
_U = 2.0**-53
# 式の外で積もった誤差の余裕: 利用者がループで足した数値 (``s += 0.1`` を N 回) を係数にすると、その誤差は式からは見えない。およそ 2^8 回分の
# 丸めを見込む (0.1 など 9 種の数の N <= 1000 の和 8991 通りの残りがすべてこの線の下。1e6 の横で消えるのは 2.8e-8 以下)
_OUTER = 256.0 * _U


def _add_terms(coeffs: Dict[int, float], err: Dict[int, float] | None, other: "Function", sign: float) -> Dict[int, float] | None:
    """``coeffs`` に ``sign * other`` (sign は ±1) の項を足し込み、誤差の見積もり ``err`` (なければ None) を更新して返す。

    同じ変数の係数を足すたびに、見積もりに ``2^-53 * (|今の値| + |足す値|)`` (2 つの数の表現の誤差と和の丸め) を足し、結果の大きさが見積もりの 2 倍以下か、
    足す前の 2 つの大きいほうの ``_OUTER`` 倍以下 (式の外で積もった誤差の余裕) なら、打ち消しの残りとみなして 0 にする。``0.1*x + 0.2*x - 0.3*x`` の x の係数は 5.6e-17 になり、残すと ``5.6e-17*x <= 0`` が x を 0 に
    固定して最適解を失うため (2026-12-26、analysis/viagg_20261226)。見積もりを持つのは 2 回以上出た変数だけで、1 度しか出ない係数には触らない。"""
    oerr = other._err
    for j, c in other.coeffs.items():
        old = coeffs.get(j)
        if old is None:
            coeffs[j] = sign * c
            if oerr is not None and j in oerr:
                if err is None:
                    err = {}
                err[j] = err.get(j, 0.0) + oerr[j]
            continue
        v = old + sign * c
        if err is None:
            err = {}
        e = err.get(j, 0.0) + _U * (abs(old) + abs(c))
        if oerr is not None:
            e += oerr.get(j, 0.0)
        err[j] = e
        coeffs[j] = 0.0 if abs(v) <= max(2.0 * e, _OUTER * max(abs(old), abs(c))) else v
    return err


class Function:
    """線形式 ``sum(coeffs[j] * x_j) + constant``。

    ``+``, ``-``, スカラー倍 ``*``、数値での割り算 ``/`` で新しい Function を作り、``<=`` / ``>=`` / ``==`` で
    Constraint を作る。式どうしの積・式での割り算・べき乗 (二次以上の式) は TypeError。

    属性:
        model: この式が属する Model。
        coeffs: 変数番号 -> 係数 の dict。
        constant: 定数項 (float)。

    ``_err`` は 2 回以上足された係数の丸めの誤差の見積もり (変数番号 -> 大きさ、なければ None。:func:`_add_terms`)。
    """

    __slots__ = ("model", "coeffs", "constant", "_err")

    def __init__(self, model: "Model", coeffs: Dict[int, float] | None = None, constant: float = 0.0):
        """式を作る。``coeffs`` は複製して保持する (省略時は空)。"""
        self.model = model
        self.coeffs: Dict[int, float] = dict(coeffs) if coeffs else {}
        self.constant = float(constant)
        self._err: Dict[int, float] | None = None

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
        f = Function(self.model, None, self.constant + rhs.constant)
        f.coeffs = coeffs
        f._err = _add_terms(coeffs, None if self._err is None else dict(self._err), rhs, 1.0)
        return f

    __radd__ = __add__

    def __iadd__(self, other):
        """``f += other``: ``f`` をその場で書き換える (項の数に比例する手間で済む。``f = f + other`` は
        毎回 ``f`` の項を複製するので、ループで足し込むと項の数の二乗の手間になる)。
        同じ Function を別の名前でも持っていれば、そちらも変わる。"""
        rhs = self._coerce(other)
        if rhs is None:
            return NotImplemented
        if rhs is self:
            rhs = self + 0.0  # 自分自身を足す (``f += f``) ときは写しを足す
        self._err = _add_terms(self.coeffs, self._err, rhs, 1.0)
        self.constant += rhs.constant
        return self

    def __isub__(self, other):
        """``f -= other``: ``f`` をその場で書き換える (``__iadd__`` と同じ)。"""
        rhs = self._coerce(other)
        if rhs is None:
            return NotImplemented
        if rhs is self:
            rhs = self + 0.0
        self._err = _add_terms(self.coeffs, self._err, rhs, -1.0)
        self.constant -= rhs.constant
        return self

    def __neg__(self):
        """``-self``。"""
        f = Function(self.model, {j: -c for j, c in self.coeffs.items()}, -self.constant)
        f._err = None if self._err is None else dict(self._err)
        return f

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
        f = Function(self.model, {j: c * scalar for j, c in self.coeffs.items()}, self.constant * scalar)
        if self._err is not None:
            k = abs(scalar)
            f._err = {j: e * k for j, e in self._err.items()}
        return f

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
                acc = t + 0.0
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
