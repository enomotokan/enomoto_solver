# heurfp の MIPLIB 240 問 (2026-11-28、親の依頼・利用者の判断「240 問で確かめてから既定化を判断」)

既定と heurfp (HEUR_ADAPT=1mkr + FP_STAGE3_LS=a) を、MIPLIB 240 問 × 1・4 スレッド × 種 1、上限 600 秒で比べる (960 回)。
台本は analysis/combo3_20261126/s2 の写しで、c3 を heurfp に置き換えただけ (分担の組み替え takeover.json・`--tail`、OOM 2 回で確定する決まりもそのまま)。

- 設定: cfg.py (def_t1・def_t4・heurfp_t1・heurfp_t4)。同じ (問題, スレッド) の def と heurfp は同じ分担で続けて回す (同じ機械・同じビルド)。
- 分担: `plan.py 6` → shards.json (6 分担、各約 19.7 時間の見積り)。
- 割り当て: 0 は私 (VB)、1 Eugj、2 FcsJ、3 Gkoa、4 Ei45、5 JJTM。
- 版: **bb9540475** (enum・nra の既定化の後の先端)。PREGD=pg の既定化 (Gm3w) は、始めた時点で届いていなかったので含まない。
  check_default は 6 問とも一致 (`check_default.out`)。heurfp の形の fuzz 7 本・cargo test は `fuzz_heurfp.out`。
- 集計: `python analysis/heurfp_20261128/s2/summ.py > analysis/heurfp_20261128/s2/summ.txt`。採用の目安: 区間の上端 ≲ 1.05、解けた数が減らない、
  全種 1.25 倍超の遅れなし、誤答 0。600 秒を越えた回は、終わってからログつきで解き直し、研磨 (`final polish`) によるものとそれ以外に分ける。

## 回し方 (分担 K)

```bash
cd /home/user/enomoto_solver
git fetch origin ccr-1beed81b-ex0uhq
git worktree add --detach /home/user/es_hf240 FETCH_HEAD
cd /home/user/es_hf240
git diff --stat bb9540475 HEAD -- src python Cargo.toml Cargo.lock pyproject.toml   # 空でなければ git checkout bb9540475 -- (同じパス)
ln -s /home/user/enomoto_solver/.miplib_cache .miplib_cache
pip install -e .
python -c "import highspy" || pip install highspy==1.15.1
python analysis/protoscreen_20261124/check_default.py          # 「全部一致」(mik-250-20-75-4 は 3277、markshare_4_0 は 265575 ノード)
python analysis/heurfp_20261128/s2/run.py K                    # → analysis/heurfp_20261128/s2/res_sK.jsonl (worktree の中)
python analysis/heurfp_20261128/s2/prog.py                     # 進み
```

- 2 時間の上限で止まったら同じコマンドで回し直す。setsid・nohup は使わない。計測の途中でビルドし直さない。同じ機械でほかの計測を重ねない。
- 結果は区切りごとに本体のチェックアウトに写して commit し、取り込んでから push する:
  `cp /home/user/es_hf240/analysis/heurfp_20261128/s2/res_sK.jsonl /home/user/enomoto_solver/analysis/heurfp_20261128/s2/` のあと、本体で add・commit・fetch・merge・push。

## 組み替え (2026-11-28 17 時、親の判断)

- 分担 3 (Gkoa) は 23 / 160 回で止まった (Gkoa のセッションでは、2 時間で止まった処理の再開が権限の判定で拒否された)。続きは J2UA が引き継ぐ。
- 遅い分担 2・3 の終わりの組を手伝いに渡す: `takeover.json` = `{"2": 25, "3": 35}`。
  - 手伝い: 分担 2 の終わりの 25 組は FinV、分担 3 の終わりの 35 組は HwBw。`run.py K --tail` で、終わりの組から逆順に `res_sK_tail.jsonl` に足す。
  - 2026-11-29 07:00 UTC ごろ追加 (親の依頼): `{"1": 28, "4": 27}`。分担 1 の終わりの 28 組は FcsJ、分担 4 の終わりの 27 組は HsTC。
    組の数は、残り (分担 1 は 95/160、分担 4 は 96/160 回の時点) の見積りの時間が持ち主と手伝いで半分ずつになる数。
  - 2026-11-29 07:05 UTC ごろ、分担 1 を `{"1": 14}` に減らした: 持ち主の Eugj が持ち分 (104 回) を終えて手が空いたので、渡した 28 組のうち
    前の 14 組を Eugj に戻し (run.py 1 で回し直す)、終わりの 14 組を FcsJ (--tail) が回す。
  - 2026-11-29 07:05 UTC ごろ追加 (親の依頼): `{"5": 12, "0": 9}`。分担 5 の終わりの 12 組は GtSC、分担 0 の終わりの 9 組は GcYE
    (どちらも別の計測 P3 を終えた約 1.4 時間後から)。組の数は、手伝いが始めるまでの持ち主の進み (直近の 1 時間あたりの回数) を引いた残りを半分にした数。
  - 2026-11-29 07:10 UTC ごろ変更: 手伝いの FcsJ が分担 1 の終わりの 14 組を短い時間で終えたので、分担 5・0 の終わりの組は
    GtSC・GcYE (始められるのが約 1.4 時間後) ではなく FcsJ が今から回す。組の数を `{"0": 12, "5": 16}` に増やした (分担 0 の残り 19 組、分担 5 の残り 27 組。
    終わりの組は短い問題が多い)。FcsJ は分担 0 の --tail の後に分担 5 の --tail を回す。
  - 2026-11-29 07:20 UTC ごろ変更: FcsJ が分担 0・5 の tail を終えたので、分担 1 を 14 → 20 組、分担 5 を 16 → 21 組に増やし、増えた分も FcsJ が
    --tail で回す (持ち主の残りの約半分。--tail は済んだ行を飛ばすので、増えた組だけが回る)。
  - 持ち主 (分担 2 の FcsJ、分担 3 の J2UA、分担 1 の Eugj、分担 4 の Ei45、分担 5 の JJTM、分担 0 の私) は、次に回し直す前に取り込んで takeover.json を読む。渡した組は飛ばす。重なった数回は後の行を取る。

## 結果 (2026-11-29 08:20 UTC、960 / 960 回、`summ.txt`)

- 版はどの分担も bb9540475 (src などを bb9540475 にそろえたビルド。行の commit 欄は worktree の先端で、分担ごとに違う)。crash・killed・取得失敗 10 回
  (rail02 t4・neos-3402454-bohle・neos-5114902-kasavu、どれも既定と heurfp の両方)。**食い違い 0**。
- 同じ回の行が複数あるとき (組み替えの重なり・やり直し) は、crash でない行のうち後の行を取る (summ.py)。

| スレッド | 比 heurfp / 既定 [95% 区間] (240 問) | 解けた数 既定 → heurfp | 既定だけ / heurfp だけ | 1.25 倍超の遅れ | 0.8 倍未満 |
|---|---|---|---|---:|---:|
| 1 | 1.006 [0.990, 1.023] | 84 → 83 | 2 / 1 | 7 | 3 |
| 4 | 1.009 [0.990, 1.029] | 113 → 110 | 3 / 0 | 11 | 9 |

- 比は中立 (区間の上端 1.023・1.029 は目安 1.05 以内)。ただし**解けた数が 1・4 スレッドとも減る** (−1・−3)。
  - 既定だけ解けた回: 1 スレッドは ns1208400 (既定 274.7 秒、道筋。combo のときから知られた害) と unitcal_7 (既定 462.5 秒)。4 スレッドは glass4 (477.4 秒)・
    netdiversion (521.2 秒)・supportcase26 (557.7 秒)。ns1208400 のほかは、既定でも 460〜560 秒かかる上限すれすれの回。
  - heurfp だけ解けた回: 1 スレッドの neos-933966 (既定は時間切れ → 169.9 秒)。4 スレッドは 0。
- 1.25 倍超の遅れ: 1 スレッド 7 問・4 スレッド 11 問。種 1 つなので「全種で」の判定はできない。これまでの計測 (P の 58 問・60 秒・種 1〜3 の base1、狙いの問題の
  600 秒、4 スレッドの遅れの問題の種 1〜8: ../README.md) では、全種 1.25 倍超の仕組みの遅れは見つかっていない。swath3 (4 スレッド 1.69) は c3 のときに HEUR_ADAPT の FP の第 3 段の仕組みとして切り分けた問題。
- 狙いの問題の 600 秒の計測 (1 スレッド 0.888・解けた数 +3) より効きは小さく、240 問では中立。

**採用の目安で**: 比は中立、食い違い 0。解けた数が減る (上限すれすれの入れ替わりが多いが、1 スレッド・4 スレッドとも減る向き) ので、目安の
「解けた数が減らない」は満たさない。1.25 倍超の遅れが仕組みかは、種 1 つでは決められない (swath3 は c3 のときに仕組みとして切り分け済み)。
600 秒を越えた回の分類は `overlog.py` (別の節) に足す。

## 既定化の判断 (2026-11-29、利用者の判断)

- **見送り**。HEUR_ADAPT=1mkr + FP_STAGE3_LS=a は既定オフの試作のまま残す (docs/improvement_history.md に記録)。
- 理由: 解けた数が 1・4 スレッドとも減った (84 → 83・113 → 110)。swath3 (4 スレッド 1.69 倍) は HEUR_ADAPT の FP の第 3 段の仕組みの害。
- FP の第 3 段の局所探索だけを既定に足す形 (FP_STAGE3=1 + FP_STAGE3_LS=a) は、別に P で測る (Fnaw)。
