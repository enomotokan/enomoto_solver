# 3 つの既定化 (2026-12-20、利用者の判断・HEAD5 の依頼)

| 環境変数 | 前の既定 | 新しい既定 | 前の形に戻す | 根拠 | commit |
|---|---|---|---|---|---|
| `ENOMOTO_MIP_ALNS_ARMS` | `cdp` | `0` (腕なし) | `=cdp` | analysis/alnsarm_recheck_20261219/README.md | 01cfbc08d |
| `ENOMOTO_MIP_LCGBANK_FIX` | `ac` | `abc` | `=ac` | analysis/wachplan_20261219/README.md 6 節・6.5 節 | 3e1b323b0 |
| `ENOMOTO_MIP_OBJRAT` | 切 | 入 | `=0` | analysis/slow_coll_20261219/README.md 5 節 | 2815a815a |

## 確かめ (3 つを入れた先端、FPUQ)

- check_default (`analysis/protoscreen_20261124/check_default.py`): 5 問は一致。mik-250-20-75-4 だけノード数が 8713 → 6101 (目的値は同じ、3 回解いて同じ)。
  - 別々に戻して切り分けた: ALNS_ARMS だけ `0` で 5893、LCGBANK_FIX の `b` だけで 8765、OBJRAT はこの 6 問の道筋を変えない。
    `ENOMOTO_MIP_ALNS_ARMS=cdp ENOMOTO_MIP_LCGBANK_FIX=ac` で前の基準 (8713) と全部一致。
  - `ref_default.json` を 6101 に書き直した (check_default.py の説明に記録)。
- fuzz 一式 (`fuzz.sh`、earlyheur の写しに `fuzz_objrat.py` 1000 問を足した 12 本、ENOMOTO_* を外した既定、本当の 1T・4T、highspy 1.16.1):
  1T・4T とも 12 本すべて bad 0 (`fuzz_t1.out`・`fuzz_t4.out`)。tiny の REFBAD 134 は既知の HiGHS 側。
  - fuzz_objrat は印なしで丸めた有理数の刻みが付いた問題が 1T 382・4T 433 問 (試作のときの `ENOMOTO_MIP_OBJRAT=1` と同じ数) で、既定で入っていることも確かめた。
- cargo test は push_checked で通した。
