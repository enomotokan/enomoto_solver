// 診断の呼び手 (cutcount_20261230/path): 当方の書き出し (N・C・R の行) を HiGHS のモデルにして、前処理なしで解き始める
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <sstream>
#include "Highs.h"
int main(int c, char** v) {
  std::ifstream f(getenv("HIGHS_PATHCMP_IN"));
  std::string l; HighsLp lp; std::vector<int> st{0}, ix; std::vector<double> va;
  auto num = [](const std::string& s) { return s == "inf" ? kHighsInf : s == "-inf" ? -kHighsInf : atof(s.c_str()); };
  while (std::getline(f, l)) {
    std::istringstream s(l); std::string t; s >> t;
    if (t == "C") { std::string a, b, x, co; int i; s >> a >> b >> i >> x >> co;
      lp.col_lower_.push_back(num(a)); lp.col_upper_.push_back(num(b)); lp.col_cost_.push_back(num(co));
      lp.integrality_.push_back(i == 0 ? HighsVarType::kContinuous : i == 1 ? HighsVarType::kInteger : HighsVarType::kImplicitInteger);
    } else if (t == "R") { std::string a, b, ac; int n; s >> a >> b >> ac >> n; lp.row_lower_.push_back(num(a)); lp.row_upper_.push_back(num(b));
      for (int k = 0; k < n; ++k) { int j; std::string w; s >> j >> w; ix.push_back(j); va.push_back(num(w)); } st.push_back(ix.size()); }
  }
  lp.num_col_ = lp.col_cost_.size(); lp.num_row_ = lp.row_lower_.size();
  lp.a_matrix_.format_ = MatrixFormat::kRowwise; lp.a_matrix_.num_col_ = lp.num_col_; lp.a_matrix_.num_row_ = lp.num_row_;
  lp.a_matrix_.start_ = st; lp.a_matrix_.index_ = ix; lp.a_matrix_.value_ = va;
  Highs h; h.setOptionValue("presolve", "off"); h.setOptionValue("threads", 1); h.setOptionValue("output_flag", getenv("DRV_LOG") != nullptr);
  h.setOptionValue("mip_heuristic_effort", 0.0); h.setOptionValue("mip_heuristic_run_feasibility_jump", false); h.setOptionValue("mip_detect_symmetry", false);
  h.setOptionValue("time_limit", 300.0);
  if (h.passModel(lp) == HighsStatus::kError) { fprintf(stderr, "passModel error\n"); return 2; }
  h.run(); fprintf(stderr, "no pathcmp: status %s\n", h.modelStatusToString(h.getModelStatus()).c_str()); return 4;
}
