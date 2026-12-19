#!/bin/sh
# PyPI の 0.1.9 を別の venv (<repo>/.v019env) に入れる (run.py の v019 が使う)。今の版は通常どおり pip install -e . で入れる。
# 使い方: sh setup_v019.sh [wheel のパス]。中身は scripts/setup_pypi.sh 0.1.9 [wheel のパス] (PyPI から機械ごとに取らない。説明はそちら)
set -e
R=$(cd "$(dirname "$0")/../.." && pwd)
exec sh "$R/scripts/setup_pypi.sh" 0.1.9 "$@"
