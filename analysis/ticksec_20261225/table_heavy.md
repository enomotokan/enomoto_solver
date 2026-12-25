問題 10

| 段 | 問題 | CPU 秒 | 手間の秒 | 秒 ÷ tick (合計) | 問題ごとの 最小 / 中央 / 最大 | ずれの大きい問題 (秒 ÷ tick、CPU 秒) |
|---|---|---|---|---|---|---|
| dual | 9 | 1121.3 | 592.4 | 1.89 | 0.39 / 2.23 / 4.41 | dano3_3 (2.2、187), triptim1 (2.2、170), s250r10 (4.4、119), satellites2-60-fs (2.8、126) |
| lcg | 8 | 231.3 | 141.4 | 1.64 | 0.30 / 1.83 / 6.29 | supportcase10 (2.9、62), rail01 (2.1、46), qap10 (2.4、25), s250r10 (1.6、29) |
| probe | 8 | 87.9 | 19.9 | 4.42 | 1.15 / 7.65 / 32.68 | rail01 (8.4、26), supportcase10 (8.1、21), satellites2-60-fs (7.2、11), savsched1 (5.0、11) |
| fj2 | 10 | 65.0 | 63.4 | 1.02 | 0.32 / 0.62 / 2.07 | savsched1 (2.1、30) |
| b:dual | 3 | 58.8 | 28.7 | 2.05 | 1.75 / 1.91 / 4.56 | dano3_5 (1.9、23), qap10 (1.7、25), satellites2-60-fs (4.6、11) |
| rest | 10 | 58.2 | -8.0 | inf | 7.52 / 48.09 / inf | savsched1 (inf、32), s250r10 (inf、15), supportcase10 (43.9、2), rail01 (52.3、2) |
| s:dual | 2 | 40.6 | 16.0 | 2.53 | 2.37 / 2.69 / 3.02 | dano3_5 (2.4、28), satellites2-60-fs (3.0、12) |
| separate | 4 | 20.1 | 18.0 | 1.12 | 0.76 / 1.32 / 3.19 | satellites2-60-fs (3.2、6), qap10 (1.8、3) |
| localmip | 4 | 17.1 | 5.3 | 3.25 | 0.91 / 2.50 / 23.80 | rail01 (23.8、5), dano3_3 (2.6、6), dano3_5 (2.4、6) |
| sym | 8 | 16.0 | 0.0 | inf | inf / inf / inf | s250r10 (inf、6), savsched1 (inf、5), rail01 (inf、2), triptim1 (inf、1) |
| reduce | 7 | 10.8 | 7.0 | 1.54 | 1.07 / 1.64 / 1.85 | savsched1 (1.6、4), s250r10 (1.9、3), rail01 (1.7、1), chromaticindex512-7 (1.7、0) |
| s:probe | 2 | 8.3 | 1.4 | 6.14 | 1.80 / 4.59 / 7.37 | satellites2-60-fs (7.4、8), qap10 (1.8、1) |
| coef_merge | 4 | 4.1 | 0.0 | inf | inf / inf / inf | savsched1 (inf、2), s250r10 (inf、1), supportcase10 (inf、0), triptim1 (inf、0) |
| clqext | 6 | 3.8 | 0.0 | inf | inf / inf / inf | savsched1 (inf、2), s250r10 (inf、1), supportcase10 (inf、0), rail01 (inf、0) |
| ipm_fac | 1 | 3.6 | 0.0 | inf | inf / inf / inf | satellites2-60-fs (inf、4) |
