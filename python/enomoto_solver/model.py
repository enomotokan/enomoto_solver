"""Model: 問題入力インターフェースの入口。

    M = Model()
    x = M.add_variable(float, 0, 10)
    y = M.add_variable(float, 0, 10)
    f = x + 2 * y
    M.set_objective(f)
    M.add_constraint(0 <= f)
    M.solve()

Model 自体は行列を持たず、変数・目的関数・制約の宣言を Rust コア (``self._core``) に
転送するだけ。行列の保持・前処理・最適化アルゴリズムは Rust コア側にある。
"""

from __future__ import annotations

import gzip
import os
import time
import warnings
from dataclasses import dataclass
from typing import List, Optional, Sequence

from . import _core
from .constraint import Constraint
from .function import Function


def _version() -> str:
    """インストールされているパッケージの版 (分からなければ空文字列)。"""
    try:
        from importlib.metadata import version

        return version("enomoto-solver")
    except Exception:
        return ""


# ``Model.solve(log=True)`` で最初に出す案内
_BANNER = (
    "ENOMOTO-Solver {version} (MIT License)\n"
    "Author: Kan Enomoto (https://enomoto-math-labo.com/en)\n"
    "For optimization consulting requests and bug reports, contact enomotokan@gmail.com\n"
)


def _fmt(v: Optional[float]) -> str:
    """ログに出す数値 (None は "-")。"""
    return "-" if v is None else f"{v:.10g}"


@dataclass(frozen=True)
class Solution:
    """``Model.solve()`` の結果。

    属性:
        status: ``"optimal"`` / ``"infeasible"`` / ``"unbounded"`` /
            ``"infeasible_or_unbounded"`` / ``"not_solved"`` のいずれか。
            制限時間で打ち切ると ``"time_limit"`` (整数最適化では暫定解があれば値が読める)、整数最適化ではさらに
            ``"node_limit"``、メモリの見張りで打ち切ると ``"memory_limit"`` (暫定解があれば値が読める)。
        objective: 解の目的値 (``"optimal"``、または打ち切り時に暫定解があるとき。それ以外は None)。
        node_limit_hit: 整数最適化でノード数上限により打ち切られたか (最適性は未証明)。
        best_bound: 整数最適化で証明済みの最良の限界 (最小化なら下界)。LP では None。
        mip_gap: 整数最適化の相対ギャップ。LP では None。
        nodes: 整数最適化で処理したノード数。LP では None。
    """

    status: str
    objective: Optional[float]
    node_limit_hit: bool
    best_bound: Optional[float] = None
    mip_gap: Optional[float] = None
    nodes: Optional[int] = None


class Model:
    """最適化モデル。変数は ``M.add_variable(型, 下限, 上限)`` で、このモデルに作る。"""

    def __init__(self):
        """空のモデルを作る。"""
        self._core = _core.PyModel()
        # MPS から読んだ列 (番号は 0 から) の名前と、そのうち求められて作った Variable (番号 -> Variable)。列ごとの Variable は
        # 1 つ約 500 B あり、大きい問題では求解中ずっと数 GB を占めるので、求められるまで作らない (analysis/memlp_20270101)
        self._read_names: Sequence[str] = ()
        self._read_variables: dict = {}
        self._variables: List["Variable"] = []  # noqa: F821 - add_variable で作った変数 (循環 import を避けるため Variable は遅延 import)
        self._has_objective = False
        self._sense = "minimize"
        self._constraints: List[Constraint] = []
        self._solution: Optional[Solution] = None
        self._name = ""  # 問題の名前 (MPS の NAME。readModel で設定)
        self._names: Optional[dict] = None  # get_variable 用の、_variables の 名前 -> Variable (遅延して作る)

    # -- 変数 --------------------------------------------------------------
    def add_variable(self, vtype, lb: float, ub: float, name: Optional[str] = None) -> "Variable":  # noqa: F821
        """型 ``vtype`` (``float`` -> 連続、``int`` -> 整数。文字列 ``"continuous"`` / ``"integer"`` も可)、
        下限 ``lb``・上限 ``ub`` (``±math.inf`` 可。絶対値 1e20 以上は無限大とみなす) の変数をこのモデルに作って返す。

            x = M.add_variable(float, 0, 10)
            b = M.add_variable(int, 0, 1, name="b")

        型が不正なら ValueError / TypeError、境界が NaN・``lb > ub``・下限 +inf・上限 -inf なら ValueError。"""
        from .types import normalize_vtype
        from .variable import Variable

        norm_vtype = normalize_vtype(vtype)
        index = self._core.add_variable(norm_vtype, float(lb), float(ub))
        lb, ub = self._core.bounds_of(index)
        v = Variable._attach(self, index, norm_vtype, lb, ub, name)
        self._variables.append(v)
        return v

    def _variable_value(self, index: int) -> float:
        """変数番号 ``index`` の解の値。解がなければ RuntimeError。"""
        if self._solution is None or self._solution_x is None:
            raise RuntimeError("Model has no solution yet — call Model.solve() first (no solution is available unless it found one)")
        return self._solution_x[index]

    # -- 問題の定義 --------------------------------------------------------
    def set_objective(self, f: Function, sense: str = "minimize") -> None:
        """目的関数 ``f`` と向き (``"minimize"`` / ``"maximize"``) を設定する
        (2 回目以降は上書き)。"""
        if not isinstance(f, Function):
            raise TypeError(f"Model.set_objective expects a Function, got {type(f).__name__}")
        if sense not in ("minimize", "maximize"):
            raise ValueError("sense must be 'minimize' or 'maximize'")
        self._has_objective = True
        self._sense = sense
        self._core.set_objective(f.nonzero_terms(), f.constant, sense)

    def add_constraint(self, g: Constraint) -> None:
        """制約 ``g`` を追加する。右辺の絶対値 1e20 以上は無限大とみなし、何も縛らない制約は解くときに外す。
        満たせない向き (``f >= inf`` など) と ``f == ±inf`` は ValueError。"""
        if not isinstance(g, Constraint):
            raise TypeError(f"Model.add_constraint expects a Constraint, got {type(g).__name__}")
        self._core.add_constraint(g.nonzero_terms(), g.sense, g.rhs)
        self._constraints.append(g)

    # -- 論理の制約 (0-1 変数の文字。1 次の行に直して add_constraint と同じ口で渡す) -------------
    # 文字は 0-1 変数 x か否定 ~x。並びは可変長の引数で渡す (list は M.add_or(*lits) のように展開する)。
    # 同じ文字の重複は 1 つとして扱う。空の並びは ValueError。戻り値は add_constraint と同じく None。
    def _add_logic(self, coeffs, const: float, sense: str, rhs: float) -> None:
        """文字の和 (係数 ``coeffs`` + 定数 ``const``) ``sense`` ``rhs`` を 1 次の制約として足す。
        変数が残らない (文字とその否定が打ち消し合った) ときは、成り立つなら何も足さず、成り立たなければ ValueError。"""
        r = rhs - const
        if not coeffs:
            ok = {"<=": 0.0 <= r, ">=": 0.0 >= r, "==": r == 0.0}[sense]
            if not ok:
                raise ValueError("the logical constraint can never hold (its literals cancel out to a false statement)")
            return
        self.add_constraint(Constraint(self, coeffs, sense, r))

    def add_or(self, *lits) -> None:
        """節: 文字 ``lits`` の少なくとも 1 つが真 (``Σ 文字 >= 1``、否定の文字 ``~x`` は ``1 - x``)。

            M.add_or(a, ~b, c)    # a ∨ ¬b ∨ c

        ``x`` と ``~x`` を両方含む節はいつも成り立つので、何も足さない。"""
        from .logic import linear_sum, literals

        ls = literals(self, lits, "add_or")
        if any((lit.var.index, not lit.negated) in {(m.var.index, m.negated) for m in ls} for lit in ls):
            return
        c, k = linear_sum(ls)
        self._add_logic(c, k, ">=", 1.0)

    def add_implies(self, a, *b) -> None:
        """含意: 文字 ``a`` が真なら、文字 ``b`` のどれかが真 (節 ``¬a ∨ b1 ∨ b2 ∨ ...``)。

            M.add_implies(a, b)       # a ⇒ b
            M.add_implies(a, b, ~c)   # a ⇒ (b ∨ ¬c)
        """
        from .logic import literal_of

        if not b:
            raise ValueError("add_implies needs a premise and at least one consequent literal")
        self.add_or(~literal_of(a), *b)

    def add_at_most_one(self, *lits) -> None:
        """高々 1 つ: 文字 ``lits`` のうち真は 1 つ以下 (``Σ 文字 <= 1``)。

            M.add_at_most_one(a, b, c)
        """
        from .logic import linear_sum, literals

        c, k = linear_sum(literals(self, lits, "add_at_most_one"))
        self._add_logic(c, k, "<=", 1.0)

    def add_exactly_one(self, *lits) -> None:
        """ちょうど 1 つ: 文字 ``lits`` のうち真はちょうど 1 つ (``Σ 文字 == 1``)。

            M.add_exactly_one(a, b, c)
        """
        from .logic import linear_sum, literals

        c, k = linear_sum(literals(self, lits, "add_exactly_one"))
        self._add_logic(c, k, "==", 1.0)

    def add_equiv(self, a, b) -> None:
        """同値: 文字 ``a`` と ``b`` の真偽が等しい (``a - b == 0``、否定の文字は ``1 - x``)。

            M.add_equiv(a, ~b)   # a ⇔ ¬b
        """
        from .logic import linear_sum, literal_of, literals

        la, lb = literals(self, [a], "add_equiv")[0], literals(self, [b], "add_equiv")[0]
        ca, ka = linear_sum([la])
        cb, kb = linear_sum([literal_of(lb)])
        coeffs = dict(ca)
        for j, v in cb.items():
            coeffs[j] = coeffs.get(j, 0.0) - v
        self._add_logic({j: v for j, v in coeffs.items() if v != 0.0}, ka - kb, "==", 0.0)

    def add_xor(self, a, b) -> None:
        """排他的論理和: 文字 ``a`` と ``b`` のちょうど一方が真 (``a + b == 1``)。2 つの文字だけを取る。

            M.add_xor(a, b)
        """
        from .logic import linear_sum, literals

        la, lb = literals(self, [a], "add_xor")[0], literals(self, [b], "add_xor")[0]
        c, k = linear_sum([la, lb])
        self._add_logic(c, k, "==", 1.0)

    def readModel(self, path: "str | os.PathLike[str]") -> None:
        """MPS ファイル ``path`` (``.mps`` / 末尾 ``.gz`` なら gzip 圧縮) を読み、この空の Model に
        変数・目的関数・制約を入れる。読み取りは Rust コア (``src/mps.rs``) が行う。

            M = Model()
            M.readModel("neos-911970.mps.gz")
            sol = M.solve()
            x = M.get_variable("C0001")
            print(sol.objective, x.value)

        変数は MPS の列の順に ``M.variables`` に並び、名前は MPS の列の名前。
        ``MARKER`` で囲まれた整数列は、``BOUNDS`` に何も書かれなければ境界 ``[0, 1]`` (HiGHS と同じ約束)。
        範囲のある行 (``RANGES``) は ``<=`` と ``>=`` の 2 本の制約になる。係数はファイルどおりに読む
        (HiGHS のように絶対値 1e-9 以下の係数を捨てることはしない)。定義されていない行・列への
        参照は警告 (``warnings.warn``) を出して飛ばす。二次の項・半連続変数・SOS は ValueError。
        境界・右辺・範囲の絶対値 1e20 以上の値は無限大とみなす (HiGHS と同じ。係数はそのまま)。
        読み込んだ後に ``add_variable`` や ``add_constraint`` で変数・制約を足してもよい。
        変数・目的関数・制約のどれかが既にある Model では ValueError。"""
        if self._variables or self._constraints or self._has_objective or self._core.n_variables():
            raise ValueError("Model.readModel needs an empty Model (create a new one with Model())")
        p = os.fspath(path)
        opener = gzip.open if p.endswith(".gz") else open
        with opener(p, "rb") as fh:
            # Rust コアが塊ごとに読む。固定欄形式で読み直すときは始めに戻して渡す
            def start():
                fh.seek(0)
                return fh

            name, self._read_names, notes = self._core.read_mps_file(start)
        if notes:
            # 定義されていない行・列への参照は飛ばして読む (HiGHS と同じ)。最初の数件だけ見せる
            shown = "; ".join(notes[:3]) + (f"; ... ({len(notes)} in total)" if len(notes) > 3 else "")
            warnings.warn(f"readModel({p!r}): {shown}", stacklevel=2)
        self._has_objective = True
        self._sense = self._core.objective_sense()
        self._name = name

    # MPS を読む口の別名 (このパッケージの他のメソッドに合わせた snake_case)
    read_model = readModel

    @property
    def variables(self) -> List["Variable"]:  # noqa: F821
        """登録順 (MPS を読んだときは列の順) の変数の一覧 (複製)。"""
        return [self._read_variable(j) for j in range(len(self._read_names))] + self._variables

    def _read_variable(self, j: int) -> "Variable":  # noqa: F821
        """MPS から読んだ列 ``j`` の変数。初めて求められたときに作り、次からは同じものを返す。"""
        v = self._read_variables.get(j)
        if v is None:
            from .variable import Variable

            lb, ub, is_int = self._core.variable(j)
            v = Variable._attach(self, j, "integer" if is_int else "continuous", lb, ub, self._read_names[j])
            self._read_variables[j] = v
        return v

    def get_variable(self, name: str) -> "Variable":  # noqa: F821
        """名前が ``name`` の変数を返す。見つからなければ KeyError。"""
        names = self._names
        if names is None or len(names) != len(self._variables):
            names = {v.name: v for v in self._variables}
            self._names = names
        # 同じ名前なら後から足した変数を返す
        if name in names:
            return names[name]
        j = self._read_names.find(name) if self._read_names else None
        if j is None:
            raise KeyError(name)
        return self._read_variable(j)

    # -- 求解 ------------------------------------------------------------
    def solve(
        self,
        lp_solver: Optional[str] = None,
        distinguish_infeasible_unbounded: bool = False,
        time_limit: Optional[float] = None,
        mip_rel_gap: Optional[float] = None,
        node_limit: Optional[int] = None,
        threads: Optional[int] = None,
        log: bool = True,
        seed: Optional[int] = None,
        *,
        root_solver: Optional[str] = None,
    ) -> Solution:
        """Rust コアで前処理と最適化を実行し、結果を Solution で返す。

        最適解が得られたかどうかにかかわらず例外は送出しない。結果は ``Solution.status``
        で判断する。``"optimal"`` のときだけ ``objective`` に値が入り、各 Variable の
        ``.value`` が読める (それ以外で ``.value`` を読むと RuntimeError)。

        ``lp_solver``: LP (整数変数を含まないモデル) の解法。整数最適化の緩和問題は常に傾き・切片双対二段解法を
        warm start で使って解くので、整数変数を含むモデルに ``"auto"`` (と ``None``) 以外を渡しても効かず、
        ``UserWarning`` を出す (求解はそのまま続ける)。

        - ``"auto"`` (既定、``None`` も同じ): ``threads`` が 2 以上なら、傾き・切片双対二段解法 (1 スレッド) と
          内点法 + クロスオーバー (残りのスレッド) を同時に解き、先に結論を出した側を採る (もう一方は打ち切る)。
          1 なら傾き・切片双対二段解法で始め、内点法 1 回分の見込みの計算量で終わらなければ、2 つを交互に
          進めて先に結論を出した側を採る (切り替えは時刻でなく計算の量で決める)。実行不能・非有界の判定は常に二段解法が出す
          (内点法 + クロスオーバーが採られるのは、単体法で最適性を確かめた基底解が得られたときだけ)。
        - ``"simplex"``: 傾き・切片双対二段解法だけ。
        - ``"ipm_crossover"``: 内点法 + クロスオーバー (Liu & Lu 2024) を最後まで続ける (押し出しに独自の
          時間の上限はない)。二段解法で解き直すのは、内点法が収束しない・実行不能か非有界の見込み・因子が大きすぎる・
          クロスオーバーを数値的に続けられない (基底を選べない、基底が特異) ときだけで、理由をログに 1 行出す。
        - ``"interior"``: 前処理も独立の IP-PMM 内点法 (基底解ではない。突き合わせ検証用)。
          自分で答えるのは最適だけで、ほか (実行不能・非有界・収束しない) は二段解法で解く。

        ``distinguish_infeasible_unbounded``: 単体法の結果状態は既定では ``"optimal"``、
        ``"infeasible"``、``"infeasible_or_unbounded"`` のいずれか。拡張双対単体法の
        段階 A が ``z^1 < 0`` で終われば有限の最適値がないことが証明されてそこで止まり、
        ``z^1 = 0`` なら非有界ではなく、段階 B で最適解を求めるか実行不能を証明する。
        True を渡すと前者も ``"infeasible"`` と ``"unbounded"`` に分ける。整数最適化では、根の緩和問題で
        ``z^1 < 0`` のとき、切片問題 (段階 B の問題) の変数を整数に制限した問題を解き、実行可能解があれば
        ``"unbounded"``、実行不能なら ``"infeasible"`` を返す (False なら ``"infeasible_or_unbounded"``)。
        ``"not_solved"`` はソルバーが判定に至らずに諦めたことを表す。

        ``time_limit`` (秒): 制限時間。LP では、期限までに結論が出なければ status ``"time_limit"`` で返す
        (前処理の途中では止まらないので、前処理が長い問題では少し超えることがある)。

        整数最適化の打ち切り条件: ``time_limit`` (秒)、``mip_rel_gap`` (相対ギャップ、既定 0)、
        ``node_limit`` (ノード数)。上限で止まると status は ``"time_limit"`` / ``"node_limit"`` になり、
        暫定解があれば ``objective`` と各 Variable の ``.value`` が読める。

        ``threads``: 使うスレッドの数 (既定は ``enomoto_solver.default_threads()``: 使える CPU の数 + 1 の半分。HiGHS と同じ)。``enomoto_solver.max_threads()`` (このプロセスが使える CPU の数) を超える値はそこで頭打ちにする。
        求解全体をこの数のスレッドで動かす。``"auto"`` で 2 以上なら、LP を上のように二段解法と内点法 +
        クロスオーバーで同時に解く。整数最適化では warm start できない緩和問題 (根など) を同じように同時に解き、根の処理の後は未処理のノードを
        スレッドの間で分け合って探索する。

        ``log`` (既定 True): 最初に作者・ライセンス・連絡先の案内と問題の大きさを、求解中は要点 (前処理の結果、
        同時実行の勝敗、整数最適化では根の LP・切除平面・探索の経過) を、最後に結果を標準出力に出す。
        False なら何も出さない。

        ``seed``: 整数最適化の乱数の種 (0 以上 2**64 未満の整数)。``None`` (既定) なら環境変数 ``ENOMOTO_T_MIP_SEED``
        (計測の台本用) の値、それもなければ 0 (以前と同じ動き)。木の中のヒューリスティクスや、並列の Feasibility Jump・Local-MIP の
        スレッドの乱数に混ぜる。1 スレッド (``threads=1``) なら同じ種で同じ結果 (ノード数・目的値) になり再現できる。2 スレッド以上では
        同じ種でもスレッドのタイミングで探索の道筋が揺れうる。種を変えて回すと、問題ごとの時間の揺れを確かめられる。負の値・2**64 以上は
        ``ValueError``、整数でなければ (``bool`` を含む) ``TypeError``。LP (整数変数のないモデル) では使わない。

        ``root_solver``: ``lp_solver`` の以前の名前 (互換のため残す。使うと ``DeprecationWarning`` を出す)。
        ``lp_solver`` と同時に指定すると ``TypeError``。
        """
        if root_solver is not None:
            if lp_solver is not None:
                raise TypeError("specify only one of lp_solver and root_solver (root_solver is the deprecated name of lp_solver)")
            warnings.warn(
                "root_solver is deprecated; use lp_solver instead",
                DeprecationWarning,
                stacklevel=2,
            )
            lp_solver = root_solver
        if lp_solver not in (None, "auto") and self._core.n_integers():
            warnings.warn(
                f"lp_solver={lp_solver!r} has no effect on a model with integer variables: "
                "the relaxations of an integer program are always solved by the slope-intercept dual two-phase method",
                UserWarning,
                stacklevel=2,
            )
        if seed is not None:
            if isinstance(seed, bool) or not isinstance(seed, int):
                raise TypeError(f"seed must be an int or None, got {type(seed).__name__}")
            if not 0 <= seed < 2**64:
                raise ValueError(f"seed must be in [0, 2**64), got {seed}")
        if log and self._has_objective:
            self._log_header(threads)
        t0 = time.perf_counter()
        result = self._core.solve(
            lp_solver=lp_solver,
            distinguish_infeasible_unbounded=distinguish_infeasible_unbounded,
            time_limit=time_limit,
            mip_rel_gap=mip_rel_gap,
            node_limit=node_limit,
            threads=threads,
            log=log,
            seed=seed,
        )
        elapsed = time.perf_counter() - t0
        status = result["status"]
        self._solution_x = result["x"]
        self._solution = Solution(
            status=status,
            objective=result["objective"],
            node_limit_hit=result["node_limit_hit"],
            best_bound=result["best_bound"],
            mip_gap=result["mip_gap"],
            nodes=result["nodes"],
        )
        if log:
            self._log_result(self._solution, elapsed)
        return self._solution

    def _log_header(self, threads: Optional[int]) -> None:
        """``solve(log=True)`` の最初の案内と問題の大きさを出す。"""
        n_int = self._core.n_integers()
        nnz = self._core.n_nonzeros()
        used = min(max(threads or _core.default_threads(), 1), _core.max_threads())
        print(_BANNER.format(version=_version()).replace("  ", " "), flush=True)
        print(
            f"Problem: {self._core.n_variables()} variables ({n_int} integer), {self._core.n_constraints()} constraints, "
            f"{nnz} nonzeros, {self._sense}; threads {used}",
            flush=True,
        )

    def _log_result(self, sol: Solution, elapsed: float) -> None:
        """``solve(log=True)`` の最後の結果の行を出す。"""
        line = f"Result: {sol.status}, objective {_fmt(sol.objective)}"
        if sol.nodes is not None:
            gap = "-" if sol.mip_gap is None or sol.mip_gap == float("inf") else f"{100 * sol.mip_gap:.2f}%"
            line += f", best bound {_fmt(sol.best_bound)}, gap {gap}, nodes {sol.nodes}"
        print(f"{line} ({elapsed:.2f}s)", flush=True)

    def __repr__(self) -> str:
        """変数数・制約数・目的関数の設定有無を示す表示用文字列。"""
        return (
            f"Model(variables={self._core.n_variables()}, "
            f"constraints={self._core.n_constraints()}, "
            f"objective={'set' if self._has_objective else 'unset'})"
        )
