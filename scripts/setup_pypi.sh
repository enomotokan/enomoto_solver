#!/bin/sh
# PyPI の公開版の enomoto-solver を別の venv に入れる (計測で公開版と比べる用)。今の版は通常どおり pip install -e . で入れる。
#
# 使い方: sh scripts/setup_pypi.sh <版> [wheel のパス]
#   例: sh scripts/setup_pypi.sh 0.2.1 /path/to/enomoto_solver-0.2.1-cp313-cp313-manylinux_2_34_x86_64.whl
# venv は <repo>/.v<版の数字だけ>env (0.1.9 → .v019env、0.2.1 → .v021env)。
#
# PyPI のダウンロード数を水増ししないため、enomoto-solver は分担の機械ごとに PyPI から取らない (利用者の指示、2026-12-01。
# 11-18 の final_20261118 では 44 分担がそれぞれ PyPI から 0.1.9 を取っていた)。wheel は 1 台で 1 回だけ
#   pip download enomoto-solver==<版> --no-deps -d <dir>
# で取り、各機械には wheel ファイルを渡して 2 つ目の引数で与える (`pip install --no-index <wheel>` で入れる。enomoto-solver は依存なし)。
# 2 つ目の引数がなければ <repo>/.v<版の数字だけ>wheel/ の wheel を使い、そこにも無いときだけ 1 回 pip download する。
# highspy は enomoto-solver ではないので PyPI から入れる。
set -e
V="$1"
[ -n "$V" ] || { echo "使い方: sh scripts/setup_pypi.sh <版> [wheel のパス]" >&2; exit 2; }
R=$(cd "$(dirname "$0")/.." && pwd)
TAG=$(echo "$V" | tr -cd '0-9')
WHL="$2"
if [ -z "$WHL" ]; then
    D="$R/.v${TAG}wheel"
    WHL=$(ls "$D"/enomoto_solver-"$V"-*.whl 2>/dev/null | head -1 || true)
    if [ -z "$WHL" ]; then
        mkdir -p "$D"
        python3 -m pip download -q "enomoto-solver==$V" --no-deps -d "$D"
        WHL=$(ls "$D"/enomoto_solver-"$V"-*.whl | head -1)
    fi
fi
[ -f "$WHL" ] || { echo "wheel がない: $WHL" >&2; exit 1; }
E="$R/.v${TAG}env"
python3 -m venv "$E"
"$E/bin/pip" install -q --no-index "$WHL"
"$E/bin/pip" install -q highspy==1.16.1   # 比較先の HiGHS は 1.16.1 にそろえる (scripts/highs_ver.py)
"$E/bin/python" -c "import enomoto_solver, importlib.metadata as m; print('v$TAG', m.version('enomoto-solver'), enomoto_solver.__file__)"
