#ifndef _STRUCTSDEF_
#define _STRUCTSDEF_

#include <vector>

struct MasterCurve {
  std::vector<double> omega;
  std::vector<double> G_prime;
  std::vector<double> G_double_prime;

  // Debug / introspection: time-domain state arrays used by GStarSlow.
  // Exposed for comparison against LP2R.exe's OutPhiPhiST dump.
  std::vector<double> t_ar;
  std::vector<double> phi_ar;
  std::vector<double> phi_ST_ar;
};

struct LP2RInput {
  double FreqMin;
  double FreqMax;
  double FreqRatio;
  
  double M_kuhn;
  double M_e;
  double GN0;
  double tau_e;
  
  double G_glass;
  double tau_glass;
  double beta_G;

  int n_comp;
  std::vector<int> p_type;
  std::vector<double> w_comp;

  std::vector<int> n_poly;
  std::vector<double> M_w;
  std::vector<double> PDI;

  bool pyVerbose;
};

struct EfficientArraysFastRouse {
  const std::vector<double> wt;
  const std::vector<double> zz;
  std::vector<bool> relax_mask;

  const std::vector<int> zi;
  const std::vector<int> max_term;

  const std::vector<size_t> offsets;
  const std::vector<double> tv2_flat;
  const std::vector<double> tv4_flat;
};

struct EfficientArrays {
  const std::vector<double> t_vec;
  const std::vector<double> tkm;
  const std::vector<double> dphi_k;
  const std::vector<double> phi_st_vec;
  const std::vector<double> dphidphi_st;
  int n;
};



struct OptionStruct {
  bool verbose;

  double FreqMin;
  double FreqMax;
  double FreqRatio;

  int n_comp;
  std::vector<int> p_type;
  std::vector<double> w_comp;

  std::vector<int> n_poly;
  std::vector<double> M_w;
  std::vector<double> PDI;

  std::vector<bool> free_mask;
  std::vector<double> fixed_values;

};


struct SolverOptions {
    int max_num_iterations = 100;
    double function_tolerance = 1e-12;
    double gradient_tolerance = 1e-12;
    double parameter_tolerance = 1e-10;
    bool verbose = false;
};

#endif