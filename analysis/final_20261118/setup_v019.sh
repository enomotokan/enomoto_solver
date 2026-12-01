#!/bin/sh
# PyPI の 0.1.9 を別の venv (<repo>/.v019env) に入れる (run.py の v019 が使う)。今の版は通常どおり pip install -e . で入れる。
#
# 使い方: sh setup_v019.sh [wheel のパス]
# PyPI のダウンロード数を水増ししないため、enomoto-solver は分担の機械ごとに PyPI から取らない (利用者の指示、2026-12-01。
# 11-18 の final_20261118 では 44 分担がそれぞれ PyPI から 0.1.9 を取っていた)。wheel は 1 回だけ
#   pip download enomoto-solver==0.1.9 --no-deps -d <dir>
# で取り、各機械には wheel ファイルを渡して引数で与える (`pip install --no-index <wheel>` で入れる)。
# 引数がなければ <repo>/.v019wheel/ の wheel を使い、そこにも無いときだけ 1 回 pip download する (取得はこの機械で 1 回だけ)。
# highspy は enomoto-solver ではないので PyPI から入れる。
set -e
R=$(cd "$(dirname "$0")/../.." && pwd)
WHL="$1"
if [ -z "$WHL" ]; then
    D="$R/.v019wheel"
    WHL=$(ls "$D"/enomoto_solver-0.1.9-*.whl 2>/dev/null | head -1 || true)
    if [ -z "$WHL" ]; then
        mkdir -p "$D"
        python3 -m pip download -q enomoto-solver==0.1.9 --no-deps -d "$D"
        WHL=$(ls "$D"/enomoto_solver-0.1.9-*.whl | head -1)
    fi
fi
[ -f "$WHL" ] || { echo "wheel がない: $WHL" >&2; exit 1; }
python3 -m venv "$R/.v019env"
"$R/.v019env/bin/pip" install -q --no-index "$WHL"
"$R/.v019env/bin/pip" install -q highspy==1.15.1
"$R/.v019env/bin/python" -c "import enomoto_solver, importlib.metadata as m; print('v019', m.version('enomoto-solver'), enomoto_solver.__file__)"
