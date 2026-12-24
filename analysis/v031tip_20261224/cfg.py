"""v031tip (0.3.1 と最新版を同じ台で並べた合計の効果、利用者への約束・HEAD5 2026-12-24) の版。
- v031: origin/main の c515cc5d5a (version 0.3.1)。PyPI からは取らない。作業木 ../es_v031 で build したもの。
- tip: 枝 ccr-1beed81b-ex0uhq の 1915ecbd83 (2026-12-24、RR2FIX=WShb の既定化の後)。以後の先端に src の変更があっても、この版に固定する。
どちらも印なしの既定 (ENOMOTO_ の環境変数は種とスレッド数だけ。OPENBLAS_NUM_THREADS=1)。"""
V031 = "c515cc5d5a4a0518647b63001972eaa18dd02512"
TIP = "1915ecbd83"
ARMS = ("v031", "tip")
TL = 300
SEEDS = (1, 2)
