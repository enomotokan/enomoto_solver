# stein15inf の対称性の検出での panic の直し (2026-12-20、HsTC)

HEAD5 の依頼 (2026-12-19)。coll2017 の分担 11 (analysis/coll2017_20261219、BUILD 1219e19da) で、stein15inf の def_t1・def_t4 が
0.5 秒で crash (rc 1) した。v021 (0.2.1)・HiGHS 1.16.1 は 1T・4T とも infeasible で正しく終わった。

## 1. 再現

- `python3 scripts/run_miplib_benchmark.py --worker-ours stein15inf.mps --time-limit 60 --threads 1` (4 も同じ):

  ```
  thread 'enomoto-0' panicked at src/mip/symmetry.rs:668:35:
  index out of bounds: the len is 15 but the index is 38
  ```

  呼ばれた順: `solve_mip` → `solve_problem_inner` → `sympre::detect_seeded` → `symmetry::detect_inner` → `verify` → `verify_moved`。
- 先端 (e89b7cdcb) でも、PyPI 0.3.0 と同じ main c004e3c73 (別の venv にソースからビルド) でも、1T・4T とも同じ panic。
  0.3.1 の直しの候補。

## 2. 原因

前処理の後 (15 列・37 行。PG(3,2) の直線 35 本の被覆 `sum >= 1` と、中身が同じで境界だけ違う全部の列の和の行 `>= 7`・`<= 8`) の
対称性の検出で、探索 [`search_part`] (と `sympre` の探り) が列 a と b を個別化した 2 つの分割 A・B を比べる。
`part_match` はセルの数と同じ番号のセルの大きさだけを比べていた。A の番号 c のセルは列・B の番号 c のセルは行という形が
この比べを通り、近道 `shortcut_part` が A の列を B の行の頂点 (番号 n 以上。ここでは 38 = 15 + 23) に写す置換を作った。
`verify_moved` が `p.cost[perm[j]]` を読んで範囲の外になった (一時の診断で、置換が `[3, 1, 2, 10, 12, 13, 5, 4, 7, 9, 6, 38, 25, 44, 0]`、
呼び手は `search_part` の近道の確かめと確かめた)。

HEAD5 の見立ての「前処理の前後・列を足す変換で古い置換が使われる」ではない。prior_gens は長さと範囲を確かめてから使っている。

## 3. 直し

`src/mip/symmetry.rs` の `part_match` で、同じ番号のセルが列か行かも同じかを比べる (セルの中は列だけか行だけ:
`Part::from_colors` の始めのセルが (列か行か, 色) で分かれ、細分化はセルを割るだけ)。対称性は列と行を入れ替えないので、
種類の違うセルがあれば A と B は同じ形ではなく、この 2 列を写す対称性はない (`None` を返すのが正しい)。

### 求解の道筋は変わるか

既定の問題では変わらない。種類の違うセルが一つでもあると、近道の置換は A のその列のセルの全部の列を n 以上の番号に写すので、
前は必ず `verify_moved` で panic した (近道は既定で使い、`part_match` の後に毎回作る)。panic しなかった求解では
`part_match` の値は前と同じ。

- check_default: 6 問とも基準と一致 (`check_default.out`)。
- `ENOMOTO_MIP_SYM_NO_SHORTCUT` (試作) では、前は形の違う分割のまま個別化を続けていた。直しの後はそこで探索をやめる。

## 4. 確かめ

- stein15inf: 1T 2.5 秒・4T 5.3 秒で infeasible。
- neos-2328163-agri (HEAD5 の知らせ、同じ 668 行で panic): 直しの版で 1T・4T とも panic せず、60 秒で時間切れ
  (1T 31407 / 下界 27058、4T 28725 / 27315)。前処理の後の問題が大きい (2236 列) ので回帰テストには入れていない。
- 0.3.0 (c004e3c73) に直しのコミットを cherry-pick した版 (別の作業木でビルド): 衝突なく当たり、symmetry のテスト 27 本が通った。
  stein15inf は 1T・4T とも infeasible、agri は 1T・4T とも panic せず 60 秒で時間切れ。直しを当てない 0.3.0 では 2 問とも 1T・4T で panic。
- 回帰テスト `mip::symmetry::tests::stein15inf_presolved_detect_keeps_cols_and_rows_apart` (前処理の後の 15 列・37 行を直接与えて検出し、
  生成元が全部列の置換かを見る)。直しの前の形では同じ panic で落ち、直しで通る。
- 新しい fuzz `scripts/mip_fuzz_sym_infeas.py` (対称性の大きい被覆の問題: Fano・AG(2,3)・PG(3,2)・巡回の STS(13)・乱数の巡回の系に、
  stein15inf と同じ全部の列の和の行を足す。半分ほどが実行不能)。
  - 直しの前の形: 300 種で 1T 45 件・4T 48 件の誤り。全部が panic (HiGHS は infeasible 27 件・optimal 18 件 (1T))。
  - 直しの版: `fuzz_syminfeas.out`。1T・4T 600 種ずつで bad 0 (実行不能 315 種)。1T は 652 秒、4T は 23.5 秒 (1T は小さい問題でも
    1 問に 1 秒ほどかかる。この直しとは別の話)。
- 既存の fuzz 一式 1T・4T (symrestart・sym2 を含む、`analysis/rootlp_iter_20261211/fuzz.sh`): `fuzz_all.out`。
- cargo test 1T・4T: push_checked。

## 5. 結果

- 既存の fuzz 一式 (`fuzz_all.out`、先端+直し、ENOMOTO_ を外した既定): 11 種 × 1T・4T の 22 本とも rc 0・bad 0
  (tiny の REFBAD 1 は既知の種 134、HiGHS 側の誤り)。symrestart・sym2 も 1T・4T とも bad 0。
  symrestart 1T は 3467 秒 (前の記録は 737 秒)。同じ時間に push_checked の cargo test とビルドが走っていた。
- 新しい fuzz (`fuzz_syminfeas.out`): 1T・4T 600 種ずつ bad 0。
- cargo test: push_checked で 1T 全部・4T mip:: が通った。HEAD5 の 0.3.0 + da6d29486a の版でも 1T 552 本・4T mip:: 237 本が通った。
- 0.3.1 は 0.3.0 (c004e3c73) にコードの直しのコミット da6d29486a だけを載せる (HEAD5)。
