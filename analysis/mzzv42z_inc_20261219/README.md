# mzzv42z 4T の暫定解の記録が最適値より良くなる件 (2026-12-19、HEAD5 の依頼)

## 1. 症状

rel240e (版 1f2b738e2) の mzzv42z の def_t4 (res_s6.jsonl) は、最適 −20540 を正しく返した。しかし次の 2 つが誤っていた。1T の記録は正しい。

- 暫定解の記録 (`MIP-INC` の行、結果の trace) に、9.9 秒から最適値より良い値 (−24740 → −39310) が並んだ。
- 結果の root_bound が −39310.16 だった。根の LP は −21476.98 なので、それより弱い。

## 2. 再現

1f2b738e2 の .so でも、今の先端 (eafa2e81e) に直しを入れる前の版でも、毎回再現した。

```
ENOMOTO_MIP_THREADS=4 ENOMOTO_MIP_TRACE_INC=1 python3 scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/mzzv42z.mps --time-limit 120 --threads 4
```

- 記録は −18970 (0.7 秒) まで正しく進む。そのあと −25230 (7.1 秒) → −29038 → −39160 → … → −39720 と、最適値より良くなっていく。
- root_bound は −39590 から −39720 の間になった。

## 3. 原因

### 3.1 何が起きていたか

一時の診断で、`record_incumbent` に来た値・その時の成分の表・スレッド・バックトレースを出して確かめた。

- mzzv42z は、外側の求解の前処理の後で 3 つの成分に分かれる (`compsplit::try_solve`、5.7 秒ごろ)。成分の大きさは 10 列・88 列・7202 列。
- 成分の表 (`INC_TRACE.comp`) は、全体で 1 つの static である。成分の求解の中の `record_incumbent(z)` は、z を「今の成分の値」として表に入れる。全体の値は「全成分の最良の和 + 定数」で出す。
- prechain の作業スレッドは、外側の前処理で起動し、成分分解に入った後も動き続ける (バックトレースは `prechain::worker` → `Shared::offer` → `record_incumbent`)。このスレッドは、元の問題 (全体) の値 −19320・−19400 を `record_incumbent` に渡していた。
- その値が今の成分 (1 番) の欄に入った。そのため、全体の値 = (全体の値 −19400) + (ほかの成分の値) となり、全体の値が二重に足された。たとえば最初の誤った値は −19400 − 750 − 4950 = −25100 (`MIP-INC 6.5512`)。
- `record_root_bound` は、記録の最良 (成分の中では成分の欄) で根の下界を上から切り詰める。成分の欄が汚れていたので、root_bound も誤った。

### 3.2 1T では起きない理由

1T では prechain の作業スレッドがない。sideflow も 1 本の中で時分けするので、成分分解の後まで残るスレッドがない。

## 4. 誤答の芽かどうか

誤答の芽ではない。汚れるのは記録 (`RUN_STATS` の best_z・last_sol・root_bound と、`INC_TRACE` の成分の表) だけで、暫定解や打ち切り値には入らない。記録の値を読む箇所は次のとおりで、どれも既定では動かない。

| 読む箇所 | 読む値 | 既定 |
|---|---|---|
| `objtarget_bounds` (FJ・Local-MIP の目標の試作) | best_z と root_bound | 切 (`ENOMOTO_MIP_OBJTARGET`) |
| `secs_since_last_incumbent` (`robust_lnsfreq`) | last_sol | 切 (`ENOMOTO_MIP_ROBUST_LNSFREQ`) |
| `secs_since_last_incumbent` (`cube_tick`) | last_sol | 切 (`ENOMOTO_MIP_CUBE`) |
| `secs_since_last_incumbent` (`cube_snap_tick`) | last_sol | 切 (`ENOMOTO_MIP_CUBEDIAG`) |
| `phase_inc` (診断) | best_z | 切 (`ENOMOTO_MIP_PHASE_INC`) |

既定の求解で狂うのは、次の 2 つだけである。

- 結果として返す root_bound と、trace・first_solution などの報告。
- 試作 OBJTARGET を入れたときの目標値。最適値より下の目標になる。ただし目標は道案内で、届かなくても解は失わないので、答えは変わらない。

## 5. 直し

暫定解を記録する側が作られたときの文脈を控え、その文脈で記録するようにした。

- `mod.rs`
  - `CompTrace` に世代 `gen` を持たせる。成分の表を置くたびに `COMP_GEN` から 1 増やして取る。
  - `inc_ctx()` は、今の文脈を返す。成分分解の中ならその表の世代、外なら 0。
  - `record_incumbent_from(ctx, z)` の中で、`whole_value(ctx, z)` が次のように扱う。

    | ctx | 扱い |
    |---|---|
    | 今の表の世代 | 今までどおり成分の値として表に入れる |
    | 0 (成分分解の前に作られた側) | 全体の値なので、表を通さずそのまま記録する |
    | 別の世代 (終わった成分分解の中で作られた側) | 全体の値に直せないので記録しない |

  - `record_incumbent(z)` は `record_incumbent_from(inc_ctx(), z)` と同じで、呼んだ時点の文脈になる。前と同じ動き。
- `prechain.rs`: `Shared` に、作ったときの文脈 `inc_ctx` を持たせる。`offer` では、その文脈で記録する。
- `sideflow.rs`: `start` で文脈を控え、`publish` に渡す。2T 以上で `g` のときの制御スレッド `mt_ctl` は、`finish` が待たずに戻ると前処理の後まで残ることがあるので、こちらも直した。
- 直さなかったもの
  - prelcg の補助スレッドは、その場で join されるので前処理の外に残らない。
  - prechain の `PRECHAIN L` (1297 行目) は、呼んだスレッドの中で同期して動く。

求解の道筋は変えない (記録だけ)。

## 6. 確かめ

- mzzv42z 4T (直した版、2 回)
  - 記録は −18840 から −20540 まで単調に進み、最適値より良い値は出なかった。
  - root_bound は −20540.98 と −20540.00 で、根の LP の値 −21476.98 以上になった。
  - 答えは 2 回とも optimal −20540。
- check_default: 6 問とも基準と一致 (`check_default.out`)。
- fuzz 一式 (TAGS=d、env なしの既定。`fuzz_all.sh`)
  - `fuzz_d_t1.out`・`fuzz_d_t4.out` は、それぞれ 16 本とも bad 0、HiGHS との比べの mismatches も 0。
  - `fuzz_symrestart_d.out` (300 問、1T・4T) は bad 0。
  - 400 問の 2 本に出る `refbad 1` は、基準の側の 1 問である。前の一式 (analysis/trgain_20261212 の `fuzz_c_t1.out`・`fuzz_c_t4.out`) にも同じく出ている。
- cargo test: push_checked の中で回し、通った (4T の mip:: の test を含む)。
