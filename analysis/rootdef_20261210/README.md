# 根の周りの既定化の確かめ (2026-12-10〜11、FcsJ)

親の依頼・利用者の承認。記録の本体は docs/improvement_history.md の「2026-12-10: 根の周りを既定にする」。

- 既定にした: `ENOMOTO_MIP_PRELCG=APQJUK`・`ENOMOTO_MIP_ROOTLCG=lo` (どちらも `=0` で前の形)。
- 保留: `ENOMOTO_MIP_ROOTRESTART2=me` (判定が壁時計の秒で 1T の決定性がずれる。手間に直してから)、`ENOMOTO_MIP_ROOTLPP=twx`
  (H7if の x の直し 7dd630db5 の後に別コミットで既定にする)。

## ファイル

- fuzz.sh: 確かめの fuzz (fuzzthreads の一式・大 M・支配列・既知の解・EQLIT、`sym` で symrestart)。
- fuzz_t1.out: 2 つの既定 (最終の版 e1af5714f) の 1T。全部 bad 0。
- fuzz_t4_3def.out・fuzz_sym_3def.out: 3 つ (RR2 を含む) の形の 4T と symrestart (1T・4T)。全部 bad 0。
  RR2 を外す変更と PRECHAIN L の窓の直しは 4T の道を変えない (前者は既定の切、後者は 1 スレッドだけの通り道)。
- res_det_a/b.jsonl: 2 つの既定 (e1af5714f) で P58 1T (種 1、60 秒) を 2 回。58 問とも一致 (解けた 42 問はノード数・目的値、
  時間切れの 16 問は打ち切りの手前までの暫定解の流れ)。
- res_detsplit_a/b.jsonl: 3 つの形でずれた 3 問 (p200x1188c・swath1・neos-1456979) を、新しい既定・前の既定・1 つずつ外した形で 2 回ずつ。
  p200x1188c は RR2 を残した形だけずれる。swath1 は PRELCG の PRECHAIN L の窓 (壁時計 3 秒) が原因で、手間の秒に直して 4 回とも 2350 ノード。
  neos-1456979 は時間切れで、前の既定でもずれる (道筋の外)。

## 途中で見つけて直したもの

- PRELCG P: 片側が無限のまま残る列の締めを成果に数えない (d27a7cac2)。ROOTLPP の x と組むと fuzz_slack の種 5363・5450 で
  前処理のかけ直しが終わらずスタックがあふれていた (SIGSEGV)。
- PRECHAIN L の 1 スレッドの FJ・Local-MIP の窓を手間の秒に (e1af5714f)。

## 2 本目: ROOTLPP=twx (2026-12-11)

- fuzz_twxfix_t1.out・fuzz_twxfix_t4.out: twx と決定性の直し (STAGEEFF・ROOTLCG l・Local-MIP の切れ端) を入れた版、highspy 1.16.1 (利用者の指示で最新版に)。
  fuzz_tiny・fuzz_tiny2 が 1 本ずつ bad (種 134・1103): HiGHS 1.16.1 が Infeasible、当方は最適 −28.59・−30.38。当方の点は元の問題で
  最大違反 2e-9 (許容 1e-6 の内)、点の目的値も一致 → 比べ先の誤り (REFBAD、HNG2 が 1.16.1 の誤りとして確認済みの種 134 と同じ型)。ほかは全部 bad 0。
- fuzz_twx_sym.out: symrestart 1T・4T bad 0 (highspy 1.15.1)。
- res_dettwx_a/b.jsonl: P58 1T の決定性 (2 回)。58 問中 57 問一致。ずれた timtab1 は下の既知の件。
- 途中で見つけて直したもの: STAGEEFF (根の後の LP プロービングの止め) を 1 スレッドでは手間の秒で (h80x6320d 1T 2 / 1 ノード)、
  ROOTLCG l の根の LP の合間の LCG を DET1T k では手間で (FinV の知らせ、ran14x18-disj-8)、FJ・Local-MIP の混合で Local-MIP の切れ端を秒のまま渡す。

## 既知の件 (直した、dc37595e1): timtab1 1T (種 1) の PRECHAIN L の前置き

PRELCG の既定 (A に含まれる PRECHAIN L) の 1 スレッドの「最初の前処理の LCG の回の前の FJ・Local-MIP」が、種 1 (`ENOMOTO_T_MIP_SEED=1`) で
走りごとに違う最初の解を出す (10 回で 1.0628e6・1.0853e6・1.1104e6・1.1704e6 の 4 通り。種 0 では 10 回同じ。PRELCG=0 の前の既定では同じ)。
Local-MIP に入るときの手間と終わりの手間 (tk_end) は毎回同じで、手の列が 576 手目あたりで分かれる。原因は調べ中 (利用者の判断で、
twx の push は既知の件として記録して先に進める)。

原因と直し (dc37595e1): 前置きは窓を手間で数える (手間の時計) が、Local-MIP の中の連続の列の LP (CONTLP、`ENOMOTO_MIP_LMIP_CONTLP`) だけは
壁時計の締め切りで単体法を止めていた。手間の時計のときは LP の期限も残りの手間で付け、壁時計は 10 倍の安全網 (1 秒以上) だけにした。
印字を足すと揺れが消えた (時刻に依る所がある) ことから絞った。直した後: timtab1 種 1 を 12 回解いて最初の解が 12 回同じ、
P58 1T の決定性 58 問とも一致 (res_detfin_a/b.jsonl)、fuzz 1T・4T は種 134・1103 の REFBAD のほか bad 0 (fuzz_final_t1/t4.out)、check_default 一致、cargo test 517 通過。

## RR2 (ROOTRESTART2=me) の判定を手間で (f86de0646、既定は切のまま)

- 1 スレッド (DET1T k) では、前処理・根の LP・カットのループ・前の再スタートの秒と期限までの残り (外側の時間の上限 − 手間の秒) を手間の秒で数える。
- res_detrr2_a/b.jsonl: RR2=me で P58 1T を 2 回。57/58 一致 (p200x1188c・swath1 は直った)。残る timtab1 は再スタート (11.8 秒) の後の木の中で分かれる
  (2 回とも最適 764772、ノード 24089 / 24600)。木のノードの区切りの LCGBANK と固定整数の LP の順が入れ替わる。調べ中。
- fuzz_rr2_t1/t4.out: RR2=me の fuzz (highspy 1.16.1)。種 134・1103 の REFBAD のほか bad 0。

## ENUM_ADAPT の時計を手間で数える (2026-12-11、9985ac2ef)

- 1 スレッド (DET1T k) では、列挙の途中の止め (ENUM_ADAPT s) と周ごとの判定の秒を、壁時計ではなく手間の秒で数える。複数スレッドと DET1T k 以外の道は前のまま。
- res_detenum_a/b.jsonl: P58 1T (種 1、60 秒) を 2 回。両方で解けた問題は、ノード数・目的値・最初の解がすべて一致。前に ENUM_ADAPT s で分かれていた physiciansched6-2 もそろった。
  ずれたのは時間切れの問題と、60 秒の際で片方だけ解けた h80x6320d・mc11・30n20b8・timtab1 (時間の上限そのものが壁時計)。
- fuzz_enum_t1/t4.out: 本当の 1T・4T とも bad 0 (fuzz_tiny の refbad 1 のみ)。check_default 一致、cargo test 521 通過。

## 残りの壁時計の部品 (根の RENS のサブ MIP・木の中の締め切り) の確かめ (2026-12-11、0f7097bb8)

- h80x6320d 1T を診断つきで 2 回解いてログを並べた。根の RENS を含むサブ MIP の道筋は 2 回とも同じで、分かれたのは遅い回だけが
  4 回目の再スタートの途中で全体の 60 秒の上限に届いた所だった (ずれは時間の上限そのもの)。
- res_det120_a/b.jsonl: 60 秒の際で片方だけ解けていた 6 問 (h80x6320d・mc11・roll3000・swath1・30n20b8・timtab1) を、上限 120 秒の 1T で 2 回。
  6 問とも両方で解け、ノード数・目的値が一致した (h80x6320d 1、mc11 4673、roll3000 3883、swath1 7762、30n20b8 45、timtab1 24089)。
  前に挙がっていた根の RENS のサブ MIP の締め切りと木の中の締め切りによるずれは、今の版では出ない (直す所はない)。
- 注: h80x6320d は上限 60 秒ではノード 2、上限 120 秒ではノード 1。時間の上限の値は道筋に入る (同じ上限なら同じ道筋)。

## RR2=me の timtab1 1T の分かれ: LCG の壁時計の安全網 (2026-12-11、ab958c520)

- 原因: 再スタート 1 回目の後の木の中で、LCGBANK の LCG を小さい手間で走らせると、`hybrid_lcg_run_tk` の壁時計の安全網
  (手間の秒の 10 倍) に先に届くことがあり、LCG の候補の数が回ごとに変わっていた。
- 直し: DET1T (手間の時計) の道だけ、安全網を「10 倍、ただし 1 秒より短くしない (全体の残りの秒は超えない)」にした。
  壁時計の道と RR2 切の既定の振る舞いの形は変えていない (既定の 1T でも、前に安全網が効いていた所だけは変わりうる)。
- prelcgeff_20261209/res_detrr2fix_a/b.jsonl: RR2=me の P58+lcgproof 69 問を 1T・種 1・60 秒で 2 回。両方で解けた 47 問は
  ノード数・目的値・最初の解がすべて一致、片方だけ解けた問題はない (timtab1 は 2 回とも 24089 ノード)。
- fuzz_lcgnet_t1/t4.out: 本物の fuzz 1T・4T とも bad 0 (fuzz_tiny の refbad 1 は前からの参照側の誤り)。check_default 全一致、cargo test 521 通過。

## RR2 (ROOTRESTART2=me) の既定化 (2026-12-12、649b42c4c)

- 上の 2 つの直し (判定を手間で f86de0646、LCG の安全網 ab958c520) の後、利用者の判断で既定にした (`ENOMOTO_MIP_ROOTRESTART2=0` で前の形)。
  比べ・確かめの数字は analysis/prelcgeff_20261209/README.md の同じ名前の節と docs/improvement_history.md。

## 1T の決定性の残りの壁時計の部品 (2026-12-12、FcsJ、HEAD5 の依頼「30n20b8 のずれを追う」)

RR2=me の既定化の後の P58 1T の決定性の確かめで出たずれを、DET1T `k` の 1 スレッドの道だけ手間で数える形に直した (壁時計の道・2 スレッド以上は変えない)。

- d35d61607: カットの選び方の比べを飛ばす判定 (`CUTSEL_PROBE_FIT` の `p`・`GAP4` の `p`) の根の LP の秒 (mzzv42z、根の LP 1.28 秒が際)。
- cc49b3145: 打ち切り値の LP プロービング (`lp_probe_cutoff`: ROOTLPP・GAP1 u・TREEFIX u・PAR4ROLE a) の時間の上限 (0.1 × tl_base)。
  30n20b8 で ROOTLPP が 80・91・96 列と変わり、ノード数 125・127・129。直した後 6 回とも 91 列・127 ノード。
- 4b87ee66a: 成分に分けて解くとき (compsplit の逐次の道) の子の `tl_base` を、外側の上限から外側の始めからの手間の秒を引いた残り
  (`det1t_left`) の大きさの比の分にする。mzzv42z で先の小さい成分と前処理の壁時計の秒で根のカットのループの上限が 5.05〜5.17 秒と変わり、
  ノード数 0 / 12。直した後 6 回とも 13 ノード。
- どれも check_default 全一致 (基準は変わらない)、cargo test 通過、1T の fuzz bad 0 (prelcgeff_20261209/fuzz_lpdet_t1.out・fuzz_csdet_t1.out)。
- 残り (未直し): 30n20b8 の木の中の LCGBANK の LCG の回が、手間の予算 (約 1 秒分) の 10 倍の壁時計 (約 10 秒) を使い、ab958c520 の壁時計の
  安全網 (10 倍) の際に乗る。LCG の探索そのものは 0.52 秒で、残りは手間に数えない仕事 (渡す節 16347 本など) とみられる。6 回中 1 回、
  安全網で止まって閉じず、時間切れ (res_detcs_a/b.jsonl)。
