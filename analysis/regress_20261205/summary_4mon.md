# 後退の調べ (rocI-4-11・pg5_34 の 1T、gen-ip054・supportcase40 の 4T)

rel240b で解けていて rel240c で時間切れになった 4 本を、同じ機械 (Xeon 2.10GHz、4 コア) で、600 秒・種 1〜3 で回し直した。

- 台本: run.py (`python run.py 問題:スレッド:種:組 ...`、組の環境変数は tags.json)、要約は summ.py。
- 結果: res.jsonl、出力は run1.out・run2.out・run3.out。ログ (logs/) はコミットしない。
- 測った版: 手順 1・2 は 9707f0b9c、手順 3 は 555655648。手順 3 までの間に入った src の差は既定オフの試作だけ。

| 問題 | 結論 | 記録 |
|---|---|---|
| rocI-4-11 1T | 本当の後退。LCGBANK=pi で LCG の取り分 q×w が 1 を超え、LCG が 600 秒のうち 573 秒を使う。先端では LCGBANK_FIX で直っている (lcgfix0 で 2/3 が時間切れに戻る) | rocI-4-11.md |
| pg5_34 1T | ぶれ (先端 2/3、全部戻しても 1/3) | pg5_34.md |
| gen-ip054 4T | 先端では出ない (6/6 最適、rel240b より速い) | gen-ip054.md |
| supportcase40 4T | 先端は種ごとに一番遅いが、半分ずつ戻した結果が単調でなく、部分を特定できない | supportcase40.md |
