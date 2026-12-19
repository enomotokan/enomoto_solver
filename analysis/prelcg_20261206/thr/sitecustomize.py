"""fuzz の台本 (scripts/mip_fuzz_*.py など) は Model.solve に threads を渡さないので、ENOMOTO_MIP_THREADS を立てても既定のスレッド数
(CPU の数 + 1 の半分) で解く (HEQ1 の指摘、2026-12-07)。このディレクトリを PYTHONPATH の先頭に置くと、threads を渡していない
Model.solve に ENOMOTO_MIP_THREADS の値を渡す (台本は変えない)。"""
import os
_th = int(os.environ.get("ENOMOTO_MIP_THREADS", "0") or 0)
if _th > 0:
    try:
        import enomoto_solver.model as _m
        _orig = _m.Model.solve

        def _solve(self, *a, **k):
            if k.get("threads") is None and len(a) < 6:
                k["threads"] = _th
            return _orig(self, *a, **k)

        _m.Model.solve = _solve
    except Exception:
        pass
