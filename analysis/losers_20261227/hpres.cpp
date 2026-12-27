// HiGHS の前処理だけを通して、残りの行・列と秒を出す: hpres <mps> 名前=値 ...
#include "Highs.h"
#include <cstdio>
#include <string>
int main(int c, char** v) { Highs h; h.setOptionValue("threads", 1); h.setOptionValue("output_flag", false);
  for (int i = 2; i < c; ++i) { std::string s = v[i]; auto k = s.find('='); if (h.setOptionValue(s.substr(0, k), s.substr(k + 1)) != HighsStatus::kOk) return 2; }
  if (h.readModel(v[1]) == HighsStatus::kError) return 3; double t = h.getRunTime(); h.presolve(); const HighsLp& p = h.getPresolvedLp();
  int nb = 0, ni = 0; for (int j = 0; j < p.num_col_; ++j) if (p.integrality_.size() && p.integrality_[j] != HighsVarType::kContinuous) { ++ni; }
  printf("PRES %s rows %d cols %d int %d nz %d time %.2f\n", h.presolveStatusToString(h.getModelPresolveStatus()).c_str(), (int)p.num_row_, (int)p.num_col_, ni, (int)p.a_matrix_.numNz(), h.getRunTime() - t); }
