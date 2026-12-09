# HNFPRE の既定を `bounds` から `full` にする (2026-12-08)

親 (HEAD5) の依頼、利用者の判断「既定にする」による。
前の記録は analysis/hnfpre_20261107.md。`bounds` を既定にしたのは analysis/cand1108zd_default_20261109.md。

## 変えたこと

- `src/mip/hnf.rs` の `mode_env()`: `ENOMOTO_MIP_HNFPRE` が無いときを `full` にした。
  - `full`: 根の境界を締めるのに加え、`hnf_register_final` で登録した合同式の表 (CongTable) で、Domain の伝播と分枝の境界を丸める。
  - `=bounds`: 前の既定 (根の境界を締めるだけ)。
  - `=0`・`off`: 切 (HNFCUT・HNFBR を使うときは前と同じく Full になる)。
  - `=count`: 数えて記録に出すだけ。
- コメントだけの直し: `src/mip/mod.rs`・`domain.rs`・`solver.rs` で「試作」としていた所を「既定 `full`」にした。
- README と docs には、HNFPRE の既定を書いた所が無かった (docs/improvement_history.md に項を足した)。

## 確かめ

確かめた版は e7fea2206 (既定を full にしたもの)。

- cargo test --release --lib: 475 通過、失敗 0 (無視 20)。
- check_default: 6 問とも基準と一致した (air03 0・neos8 0・exp 0・qnet1 10・mik 3615・markshare 208456)。bounds のときと同じ。
- full が既定で効いていること: flugpl で「HNFPRE: final table: 4 congruences」が出る。1T の節点は bounds の 55 から 1 に減り、最適値は同じ 1201500。
- 本当の 1T・4T の fuzz (analysis/fuzzthreads_20261207/fuzz_default.sh 1 と 4): 15 本すべて誤答 0・不一致 0。
  記録は fuzz_t1.out・fuzz_t4.out。
- 合同式の fuzz (fuzz_hnf.py 1000 0 と 1000 1000、1T・4T): 4000 問で誤答 0。実行不能と最適がおよそ半々。記録は fuzz_hnf.out。
- PRELCG=A の上の fuzz (mip_fuzz_vs_highs 300 0、1T・4T): 誤答 0。記録は fuzz_prelcg.out。

## P58 (60 秒、種 1・2、1T・4T)

`bounds` (前の既定) と `full` を比べた (cfg.py・plan.py・run.py・summ.py、結果は res_s0.jsonl、集計は summ.txt)。
464 回で crash・取得失敗は 0、状態と最適値の食い違いは 0。

| スレッド | 比 full / bounds (ずらし 1 秒) | 95% 区間 | 解けた数 bounds → full | 両方時間切れの主ギャップ bounds → full |
|---|---:|---|---|---|
| 1T | 0.992 | [0.984, 1.001] | 80 → 80 | 0.1571 → 0.1545 (36 回) |
| 4T | 0.991 | [0.967, 1.016] | 94 → 94 | 0.0221 → 0.0318 (22 回) |

- 中立 (わずかに速い側)。1.25 倍を越える遅れは全種そろっては無い。
- 4T で比が 1.25 を越えたのは mas76 (1.31) だけ。
  mas76 は 1T で節点の数が bounds と全く同じ (合同式が出ない) ので、4T の並列の揺れ (種 2 で 6.7 秒 → 12.3 秒) とみる。
- 4T の時間切れの主ギャップがやや広がったが、22 回の平均で揺れの範囲。

### 合同式が出る問題 (P58 の中)

| 問題 | 設定 | 種 1 (秒・節点) | 種 2 (秒・節点) |
|---|---|---|---|
| flugpl | bounds_t1 | 0.04・55 | 0.05・55 |
| flugpl | full_t1 | 0.07・1 | 0.04・1 |
| flugpl | bounds_t4 / full_t4 | 0.09・0 / 0.09・0 | 0.09・0 / 0.09・0 |
| neos-3083819-nubu | bounds_t1 | 5.07・16 | 5.40・143 |
| neos-3083819-nubu | full_t1 | 4.73・16 | 4.24・143 |
| neos-3083819-nubu | bounds_t4 | 5.01・77 | 4.35・53 |
| neos-3083819-nubu | full_t4 | 3.09・87 | 4.39・57 |

- 最適値はどれも同じ (flugpl 1201500、neos-3083819-nubu 6307996)。問題単位の比は neos-3083819-nubu が 1T 0.88・4T 0.83、flugpl は 1.01・1.00。
- maritime-jg3d9・enlight・neos-952987 など、合同式の効く他の問題は P58 に無いので、ここでは測っていない。
