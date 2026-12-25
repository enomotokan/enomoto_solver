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
   git rev-parse 'HEAD^{tree}'          # 1954d483a609eea60d1b6e34372ea54d2be78041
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
| fuzz_smallcoef 2000 問の誤答 (1T / 4T) | 59 / 59 (0.3.1 は 60 / 58) |
| cargo test (1T 全部 / 4T の mip::) | 560 passed / 243 passed、失敗 0 |
| fuzz 一式 (17 種類を 1T・4T、計 34 本) | 新しい誤答なし。不一致は 0.3.1 か手前の版でも出る種だけ (広い係数の 30・76・86・121・186・262・295・312・314・348・5161・5215、ci の 3183・3726) |
| P58 4T (30 秒) | 58 問 (optimal 39・time_limit 19)、誤答・落ち 0 |
| P58 1T の道筋 (30 秒、0.3.1 と比べる) | 58 問中 56 問が同じ。違う 2 問 (mas74・ns1116954) は時間切れで、解き直し中 |
| wheel、fuzz_slack のメモリ | 走行中 |

P58 と fuzz 一式は、e9d8d1004 を足す前の C で回しました。足した変更は `lp_solver="interior"` を選んだときだけ通るので、結果はそのまま使えます。cargo test と `interior` の fuzz は、足した後に回しました。

## 残る危険
- 係数がとても小さい問題や幅の広い問題では、解があるのに「実行不能」と答えることがまだあります (0.3.1 と同じ程度)。fuzz_smallcoef の C の誤答は、1T 59 問のうち 47 問、4T 59 問のうち 48 問がこの型です。直しは作業枝の f6bb2b603・fcef2c838 で、変更が大きいので 0.3.3 の候補です。
- 最後の研磨で目的値がわずかに悪くなった点を「最適」と返すことがあります (0.3.1 で見つかっているのは fuzz_smallcoef の種 787 の 1 問、ずれ 6e-4)。
- aarch64・Windows・macOS の wheel は手元では確かめられません。push の後の workflow のテストが最初の確かめになります。
- 公開の workflow で回るテストは `tests/test_model.py` (pytest) だけです。cargo test は回らないので、台が混むと落ちる `small_markshare_matches_brute_force` で公開が止まることはありません。
