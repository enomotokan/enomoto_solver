# BOUNDGAP の席を閉じるときに残した差分 (2026-12-29)

- `es_ts.patch`: `ad412bbd54` からの差分。診断だけ (本体には入れない)。カットの分離で、同じ入力の計算がくり返される回数と手間を数える (`dupdiag`)。
- ほかの脇の作業木の差分は記録済みなので、ここには置かない: 解の動きのログ (CUTMOVE) は `src` に、CUTPROG の 3 つの形は `../boundgap_20261224/cutprog*.patch` に、LIFTSPP_IDX と FMELIM_SORT は `src` にある。
