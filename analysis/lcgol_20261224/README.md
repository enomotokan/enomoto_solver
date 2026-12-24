# `ENOMOTO_MIP_LCGOBJSTEP=ol` の比べ直し (2026-12-24)

発端: neos-873061 の 4T で `ENOMOTO_MIP_ROOTLP_CRASH=t` がメモリ切れになり、`ol` (LCG の学んだ線形の行の伝播にも、連続列の締め幅の下限を当てる) で止まった
(analysis/rootlp_20261224 の 7 節)。前の比べ (analysis/savsched_oom_20261211 の 7 節、版 182043033e) は古いので、今の版で既定と比べ直す。既定はまだ変えない。

- 作業表: `jobs_ol_t1.json` (P58 1T 種 1・2 と noswot 種 3、234 本)、`jobs_ol_t4.json` (wachplan 4T 種 1〜3 と P58 4T 種 1・2、238 本)。どれも 300 秒。
- 走らせ方: `python3 analysis/lcgol_20261224/run_ab.py <作業表> <結果.jsonl> <ビルド済みの作業木>` (同時に 1 本。最大 RSS を `max_rss_mb` に記録)。
- まとめ: `python3 analysis/tickscan_20261224/ana_ab.py <結果>` (時間の比)、`python3 analysis/lcgol_20261224/summ.py <結果>` (RSS と、時間切れの暫定解)。
