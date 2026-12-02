# PyPI の enomoto-solver 0.2.1 の wheel (計測で公開版と比べる用)

PyPI のダウンロード数を水増ししないため、PyPI から 1 回だけ `pip download enomoto-solver==0.2.1 --no-deps` で取ったものを、
計測の各機械へ配るためだけに置く枝 (利用者の承認、2026-12-02)。開発の枝には入れない。

使い方 (各機械で):

    git fetch origin wheels-v021
    git show FETCH_HEAD:enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl > /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl
    sh scripts/setup_pypi.sh 0.2.1 /tmp/enomoto_solver-0.2.1-cp39-abi3-manylinux_2_28_x86_64.whl
