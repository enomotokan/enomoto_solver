# 0.3.2 の公開の準備 (候補 C、2026-12-24)

**まだ公開していません。main への push がそのまま PyPI への登録になるので、下の手順は利用者の了解を得てから実行します。**

## 中身
0.3.1 (c515cc5d5a) に、誤答の直しだけを足した版です。差分は `C.patch` (7 コミット、`git am` で当たる) です。

| コミットの中身 | 作業枝の元 |
|---|---|
| 続けて解くと、前の問題の情報が残って誤答する | 3c077e28b |
| 前処理が見つけた解を捨てて「実行不能」と答える | 2484c1c83 |
| 版番号 0.3.2 (`Cargo.toml`・`Cargo.lock`) と変更履歴 | — |
| 平行でない行をまとめる、部分に分けた求解の許容が粗い | 8be29760b |
| `lp_solver="interior"` が、解があるのに「実行不能」と答える | 49348084c・aa2738d3d・e9d8d1004 |
| 複数スレッドの再スタートの後に、正しい解を捨てる | 77719dde9 |

作業枝との違い:
- 8be29760b は `src/mip/mod.rs` の衝突 3 か所を手で解きました。
- interior の直しは、0.3.1 に `src/simplex/lpcheck.rs` がないので、点が元の行を守るかの確かめだけを `src/solver.rs` に写しました。結論が出ないときに渡す先は 0.3.1 の単体法です。
- 77719dde9 は `src/mip/solver.rs` の変更は同じで、テストだけ 0.3.1 で動く形に書き直しました。

## 公開の手順 (了解の後)
1. 手元で作り、確かめた物と同じかを見る。
   ```
   git fetch origin main
   git rev-parse origin/main            # c515cc5d5a… のままであること。違えば止める
   git worktree add --detach ../rel032 origin/main
   cd ../rel032
   git am <作業枝の場所>/analysis/infeas_20261224/release032/C.patch
   git rev-parse 'HEAD^{tree}'          # bc20ccf0c60ededc1144a09b72a175b868e6f12d
   ```
2. main へ push する。**これで公開が始まる。**
   ```
   git push origin HEAD:main
   ```
3. GitHub の Actions の release を見る。済んだら、新しい仮想環境で確かめる。
   ```
   python3 -m venv /tmp/v032 && /tmp/v032/bin/pip install enomoto-solver==0.3.2
   /tmp/v032/bin/python -c "import enomoto_solver; print(enomoto_solver.__version__)"
   ```

## workflow (`.github/workflows/release.yml`) が動くきっかけ
- **main への push**: 版が PyPI になければ、各 OS の wheel と sdist を作り、テストが全部通ってから PyPI に登録します。テストが 1 つでも落ちれば登録しません。
- develop への push・PR・手動の実行: ビルドとテストだけです。登録はしません。
- タグと GitHub Release は使っていません。
- 登録は GitHub の環境 `pypi` を通ります。そこに人の承認の段があるかは、権限がなく確かめられていません。

## workflow が途中で落ちたとき
過去の main の実行は 65〜117 分かかっています (2026-11-27〜12-20 の 6 回)。
- 登録 (publish) より前で落ちたとき: 何も公開されていません。
  - 通信や機械の都合なら、Actions の画面で「Re-run failed jobs」を選びます。版番号はそのままで構いません。
  - ソースやテストが原因なら、直したコミットを main に push します。0.3.2 はまだ登録されていないので、同じ番号のまま公開まで進みます。
- 登録の途中で落ちたとき: 一部のファイルだけが PyPI に載っていることがあります。先に PyPI の 0.3.2 のファイル一覧を見ます。
  - 1 つも載っていなければ「Re-run failed jobs」でやり直せます。
  - 一部が載っていれば、載っている物と同じ名前のファイルは登録し直せず、やり直しは失敗します。workflow の全体をやり直しても、版が PyPI にあると見なされて登録は飛ばされます。0.3.2 を yank し、0.3.3 として出し直します。

### すぐ使える形 (run 51707589908、main の db7d32ef9d)
まず、どの段が落ちたかを見ます。

```
R=repos/enomotokan/enomoto_solver
gh api "$R/actions/runs/51707589908/jobs?per_page=100" --jq '.jobs[]|[.id,.name,.status,.conclusion]|@tsv'
gh api $R/actions/jobs/<ジョブの id>/logs | tail -80          # 落ちたジョブの記録
curl -s https://pypi.org/pypi/enomoto-solver/0.3.2/json | python3 -c "import json,sys; print(*[u['filename'] for u in json.load(sys.stdin)['urls']],sep='\n')"
```

| 落ちた段 | PyPI の様子 | すること |
|---|---|---|
| linux・windows・macos・sdist・test、通信や機械の都合 | 0.3.2 は載っていない | `gh api -X POST $R/actions/runs/51707589908/rerun-failed-jobs` |
| 同じ段、ソースかテストが原因 | 0.3.2 は載っていない | 直したコミットを main に push する (版は 0.3.2 のまま)。中身が変わるので、利用者の了解を取り直す |
| publish、認証や通信の都合 | 0.3.2 は載っていない | `rerun-failed-jobs` |
| publish の途中 | 一部のファイルだけ載っている | 0.3.2 を yank し、0.3.3 として出し直す (利用者の了解が要る) |

やり直しは「落ちたジョブだけ」にします。

## 戻し方
- PyPI は同じ版を二度登録できません。**公開した後に消して同じ番号で出し直すことはできません。**
- push の後、登録の前に止めたいとき: Actions の画面で実行を取り消す。
- 登録の後: PyPI の画面で 0.3.2 を yank する (新しく入れる人には 0.3.1 が選ばれる。番号を指定した人には入る)。直した物は 0.3.3 として出す。
- main のソースを戻すとき: 7 コミットを `git revert` して push する。版番号は 0.3.1 に戻り、PyPI に登録済みなので再登録は起きない。

## 確かめ
| 確かめ | 結果 |
|---|---|
| 種 1111 (2T・4T、40 回ずつ) | 直しを切ると誤答 38・38、入れると 0・0 |
| Netlib 93 問 `lp_solver="interior"` (1T) | 誤答 0 (0.3.1 は 59) |
| 広い係数の LP の fuzz、interior 1500 問 (通常 / `WIDE_EQ=all`) | 不一致 10 / 18 (0.3.1 は 979 / 941)。残りは `simplex` で解いたときと同じ種 |
| `interior` 以外の LP の経路 (広い係数の LP、auto 3000 問・simplex 3000 問) | 答えの行が 0.3.1 と全部同じ |
| fuzz_smallcoef 2000 問 (1T / 4T) | 本当の誤り 7 / 8 (0.3.1 は 8 / 8)。分け方と内訳は下の節 |
| cargo test (1T 全部 / 4T の mip::) | 560 passed / 243 passed、失敗 0 |
| fuzz 一式 (17 種類を 1T・4T、計 34 本) | 新しい誤答なし。不一致は 0.3.1 か手前の版でも出る種だけ (広い係数の 30・76・86・121・186・262・295・312・314・348・5161・5215、ci の 3183・3726) |
| P58 4T (30 秒) | 58 問 (optimal 39・time_limit 19)、誤答・落ち 0 |
| P58 1T の道筋 (30 秒、0.3.1 と比べる) | 58 問中 56 問が同じ。違う 2 問 (mas74・ns1116954) は時間切れで、静かな台で 60 秒で解き直すと同じになった (時計による揺れ) |
| fuzz_slack 種 5224 (0.3.1 / C、10 回ずつ) | 1T は最大 64 / 65 MB、4T は最大 83 / 86 MB。どちらも 0.3 秒以内 |
| fuzz_slack 種 0〜5999 (4T、C) | 最大 122 MB。不一致は種 2313 の 1 つで、0.3.1 も同じ (HiGHS が -1e-6、こちらが 0。許容の境目) |
| wheel (LTO + PGO、base と v3 の 2 本入り) | 作成でき、PGO の hash mismatch は 0。新しい仮想環境で、版の表示 0.3.2、`tests/test_model.py` 49 件が auto・base・v3 とも通る |
| wheel で直した種 (base・v3、1T・4T) | 3213・8012・5155 は正しい。1111 は 20 回ずつ、計 80 回で誤り 0。`interior` の fuzz 500 問は誤り 0 |

変更履歴の文は wheel を作った後に直しましたが、`docs/` は wheel にも sdist にも入らず、ほかのファイルは wheel を作ったときと同じです。手元の wheel は manylinux_2_39 の名札なので、確かめ用です。配る物は workflow が作ります。

P58 と fuzz 一式は、e9d8d1004 を足す前の C で回しました。足した変更は `lp_solver="interior"` を選んだときだけ通るので、結果はそのまま使えます。cargo test と `interior` の fuzz は、足した後に回しました。

## fuzz_smallcoef の分け直し
fuzz の照合は倍精度なので、不一致を WIDECOEF の道具 (`analysis/widecoef_20261224/exact032/`、有理数だけの分枝限定) で分けました (`cls_C.py`、結果は `raw/C_cls.txt`)。

| 版 | 不一致 | 本当の誤り | 許容の内の「実行不能」 | 許容の内の値 | 厳密に正しい | 結論なし (不一致の外) |
|---|---|---|---|---|---|---|
| 0.3.1 1T | 60 | 8 | 42 | 2 | 8 | 0 |
| C 1T | 59 | 7 | 42 | 2 | 8 | 0 |
| 0.3.1 4T | 58 | 8 | 42 | 2 | 6 | 3 |
| C 4T | 59 | 8 | 42 | 2 | 7 | 1 |

- 「許容の内の実行不能」の 42 件は、厳密には解がありませんが、右辺を丸め 1 つ分緩めれば全部に解があります。**許容 1e-6 なら解を返すべき問題で、「問題なし」ではありません。**
- C の本当の誤り: 1T は 136・787 (値) と 351・443・1357・1726・1742 (実行不能)。4T はこれに 1751 (実行不能) が加わります。
- 0.3.1 から消えたもの: 1T の 1751、4T の 1111。
- 一式の走りで増えたのは 4T の 1726 だけです。0.3.1 も 20 回中 19 回が同じ誤りなので、C のせいではありません。
- 654 は 4T でだけ、走りによって誤ります (1016.60、厳密には 1009.92)。120 回ずつで 0.3.1 は 17 回、C は 12 回です。296 の 4T の「結論なし」も、120 回ずつで 7 回と 11 回で、差とは言えません。
- 調べたのは fuzz が不一致と言った種だけです。

## 残る危険
- 係数がとても小さい問題や幅の広い問題では、解があるのに「実行不能」と答えることがまだあります (0.3.1 と同じ程度)。数は上の節のとおりです。直しは作業枝の f6bb2b603・fcef2c838 で、変更が大きいので 0.3.3 の候補です。
- 最後の研磨で目的値がわずかに悪くなった点を「最適」と返すことがあります (fuzz_smallcoef の種 787: −20.51037、厳密には −20.51081)。
- aarch64・Windows・macOS の wheel は手元では確かめられません。push の後の workflow のテストが最初の確かめになります。
- 公開の workflow で回るテストは `tests/test_model.py` (pytest) だけです。cargo test は回らないので、台が混むと落ちる `small_markshare_matches_brute_force` で公開が止まることはありません。
