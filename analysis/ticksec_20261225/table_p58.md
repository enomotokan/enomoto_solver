問題 57

| 段 | 問題 | CPU 秒 | 手間の秒 | 秒 ÷ tick (合計) | 問題ごとの 最小 / 中央 / 最大 | ずれの大きい問題 (秒 ÷ tick、CPU 秒) |
|---|---|---|---|---|---|---|
| dual | 41 | 450.7 | 312.5 | 1.44 | 0.40 / 1.56 / 4.85 | cvs16r128-89 (2.0、32), ns1116954 (1.9、28), roll3000 (1.8、27), neos-1456979 (1.6、29) |
| rest | 36 | 342.1 | 262.2 | 1.30 | 0.73 / 1.56 / inf | supportcase26 (2.9、20), timtab1 (2.7、19), neos5 (2.4、19), eil33-2 (1.5、26) |
| b:dual | 31 | 124.0 | 89.5 | 1.39 | 0.69 / 1.36 / 3.44 | cvs16r128-89 (2.1、16), h80x6320d (2.2、10), mc11 (1.9、10), swath1 (3.4、6) |
| s:separate | 32 | 95.0 | 80.6 | 1.18 | 0.61 / 1.17 / 2.42 | gen-ip054 (2.2、6), timtab1 (1.8、5), supportcase26 (1.9、4), mas74 (1.6、4) |
| separate | 42 | 94.4 | 94.3 | 1.00 | 0.54 / 0.99 / 2.16 | timtab1 (2.2、8), supportcase26 (1.5、8), noswot (1.9、1), gen-ip054 (1.8、0) |
| lcg | 22 | 60.5 | 64.9 | 0.93 | 0.47 / 0.87 / 1.85 | noswot (1.8、10), graph20-20-1rand (1.8、1), misc07 (1.5、0) |
| s:dual | 35 | 59.0 | 51.0 | 1.16 | 0.73 / 1.17 / 2.67 | h80x6320d (2.5、2), ns1116954 (1.6、2), swath1 (2.7、1), rout (1.9、1) |
| probe | 17 | 36.6 | 14.6 | 2.51 | 0.91 / 2.92 / 6.86 | ns1116954 (6.9、6), mzzv42z (2.6、6), neos8 (2.9、5), nw04 (5.4、2) |
| s:probe | 11 | 26.5 | 14.2 | 1.86 | 1.23 / 2.15 / 4.41 | blp-ar98 (2.1、5), swath1 (3.0、2), neos-1456979 (3.7、2), supportcase26 (4.4、1) |
| lp | 23 | 23.9 | 0.0 | inf | inf / inf / inf | neos5 (inf、2), pk1 (inf、2), gen-ip002 (inf、2), ran14x18-disj-8 (inf、2) |
| branch | 21 | 18.9 | 1.0 | 18.82 | 4.53 / 275.88 / inf | supportcase26 (4.5、2), eil33-2 (4.9、2), pk1 (686.1、1), mas74 (1017.6、1) |
| fj2 | 14 | 18.5 | 42.5 | 0.43 | 0.23 / 0.32 / 0.82 |  |
| sym | 9 | 12.1 | 0.0 | 362.32 | inf / inf / inf | ns1116954 (inf、4), nw04 (inf、2), neos-827175 (inf、1), neos-860300 (inf、1) |
| zi_round | 16 | 10.6 | 0.0 | inf | inf / inf / inf | bppc4-08 (inf、1), eil33-2 (inf、1), blp-ar98 (inf、1), roll3000 (inf、1) |
| alns_cp | 11 | 8.3 | 2.2 | 3.79 | 1.76 / 3.48 / inf | gen-ip054 (4.4、2), blp-ar98 (inf、1), neos-860300 (inf、1), noswot (1.8、1) |
| s:feasibility_pump | 2 | 6.0 | 1.8 | 3.28 | 1.81 / 3.23 / 4.66 | supportcase26 (4.7、4), swath1 (1.8、1) |
| s:randomized_rounding | 4 | 5.2 | 1.5 | 3.41 | 1.43 / 3.57 / 4.92 | supportcase26 (4.9、3), mas74 (3.7、0), mas76 (3.4、0) |
| b:lp | 6 | 5.0 | 0.0 | inf | inf / inf / inf | h80x6320d (inf、1), swath1 (inf、1), blp-ar98 (inf、1), mc11 (inf、1) |
| randomized_rounding | 4 | 4.9 | 2.7 | 1.78 | 0.80 / 2.24 / 5.04 | supportcase26 (3.4、1), nw04 (5.0、0) |
| localmip | 5 | 4.3 | 7.6 | 0.57 | 0.39 / 0.77 / 1.10 |  |
| ipm_fac | 5 | 3.9 | 0.0 | inf | inf / inf / inf | neos-860300 (inf、1), roll3000 (inf、1), blp-ar98 (inf、0), h80x6320d (inf、0) |
| simple_rounding | 4 | 3.4 | 0.0 | 1344.28 | inf / inf / inf | eil33-2 (inf、1), neos5 (inf、0), ran14x18-disj-8 (inf、0), mc11 (inf、0) |
| root_cuts/pick | 4 | 3.2 | 0.8 | 3.97 | 1.58 / inf / inf | h80x6320d (inf、1), 30n20b8 (2.1、1), blp-ar98 (inf、0), neos-827175 (1.6、0) |
| s:lp | 4 | 3.2 | 0.0 | inf | inf / inf / inf | gen-ip054 (inf、0), noswot (inf、0), ran14x18-disj-8 (inf、0), h80x6320d (inf、0) |
