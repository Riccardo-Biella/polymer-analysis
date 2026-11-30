#include "../include/LP2R.h"
#include <chrono>
#include <vector>
#include <iostream>

/** \file
  * \breif Calculate and output frequency responses
  *
  * \param[in] fRh File handle for mechanical response
  * \param[in] fDi File handle for dielectric response
  */

MasterCurve LP2R::CalcGstar(void)
{
 
  FreqMin=FreqMin*tau_e;
  FreqMax=FreqMax*tau_e;
  double freq=FreqMin/FreqRatio;


  std::chrono::duration<double> total_GstarSlow_precalc(0.0);
  std::chrono::duration<double> total_GstarRouse_precalc(0.0);

  std::vector<double> omega;
  std::vector<double> G_prime;
  std::vector<double> G_double_prime;

  const int n = t_ar.size();

  const std::vector<double> &t_vec = t_ar;
  const std::vector<double> &phi_vec = phi_ar;
  const std::vector<double> &phi_st_vec = phi_ST_ar;


  // Precompute differences used repeatedly
  auto precalc_start = std::chrono::high_resolution_clock::now();
  std::vector<double> wt(npoly, 0.0);
  std::vector<double> zz(npoly, 0.0);
  std::vector<double> invZ(npoly, 0.0);
  std::vector<bool> relax_mask(npoly, false);
  std::vector<int> zi(npoly, 0.0);
  std::vector<int> max_term(npoly, 0.0);
  
  for (int i=0; i<npoly; ++i) {
      wt[i] = LPoly[i]->wt;
      zz[i]=LPoly[i]->Z_chain;
      relax_mask[i] = LPoly[i]->relax_free_Rouse;
  }
  
  // max_term is the last mode index (inclusive). As in LP2R_Original:
  // longitudinal modes 1..zi-1, internal Rouse modes zi..ceil(N_e*Z)-1.
  #pragma omp simd
  for (int i=0; i<npoly; ++i) {
      zi[i] = (int) ceil(zz[i]);
      max_term[i] = std::max(zi[i], (int)ceil(N_e * zz[i])) - 1;
  }

  std::vector<size_t> offsets(npoly);
  
  size_t total_modes = 0;
  for (int i=0; i<npoly; ++i) {
    offsets[i] = total_modes;
    total_modes += max_term[i] + 1; // +1 to allow indexing p starting at 1
  }
  
  std::vector<double> tv2_flat(total_modes);
  std::vector<double> tv4_flat(total_modes);
  #pragma omp parallel for
  for (int i=0; i<npoly; ++i) {
    const double invZ = 1.0 / zz[i];
    size_t off = offsets[i];
    
    for (int p = 1; p <= max_term[i]; ++p) {
      const double tv =(double) p * invZ;
      const double tv2 = tv * tv;
      tv2_flat[off + p] = tv2;
      tv4_flat[off + p] = tv2 * tv2;
    }
  }

  const EfficientArraysFastRouse eff_arr_Rouse{ wt, zz, relax_mask, zi, max_term, offsets, tv2_flat, tv4_flat }; auto precalc_end = std::chrono::high_resolution_clock::now();
  total_GstarRouse_precalc += precalc_end - precalc_start;
  
  auto precalc_start1 = std::chrono::high_resolution_clock::now();
    
  
  std::vector<double> dphi_k(n, 0.0);
  #pragma omp simd
  for(int k=1; k<n; ++k){
    dphi_k[k] = phi_vec[k-1] - phi_vec[k];
  }

  std::vector<double> dphiST_m(n, 0.0);
  #pragma omp simd
  for(int m=1; m<n; ++m){
    dphiST_m[m] = pow(phi_st_vec[m-1], Alpha) - pow(phi_st_vec[m], Alpha);
  }

  std::vector<double> tkm (n*n, 0.0);
  #pragma omp parallel for collapse(2) schedule(static)
  for (int k=1; k<n; ++k) {
    for (int m=1; m<n; ++m) {
      const double tk = t_vec[k];
      const double tm = t_vec[m];
      tkm[k*n + m] = tk*tm/(tk+tm);
    }
  }
  
  std::vector<double> dphidphi_st (n*n, 0.0);
  #pragma omp parallel for collapse(2) schedule(static)
  for (int k=1; k<n; ++k) {
    for (int m=1; m<n; ++m) {
      dphidphi_st[k*n + m] = dphi_k[k]*dphiST_m[m];
    }
  }
  
  const EfficientArrays eff_arrays{t_vec, tkm, dphi_k, phi_st_vec, dphidphi_st, n};

  auto precalc_end1 = std::chrono::high_resolution_clock::now();
  total_GstarSlow_precalc += precalc_end1 - precalc_start1;
  
  // compute how many frequency steps:
  int freq_count = 0;
  while (freq < FreqMax) {
    freq *= FreqRatio;
    freq_count++;
  }


  std::vector<double> freqs; 
  freqs.reserve(freq_count);
  {
    double f = FreqMin / FreqRatio;
    for (int i=0; i<freq_count; ++i) {
      f *= FreqRatio;
      freqs.push_back(f);
    }
  }

  // reserve outputs
  omega.assign(freq_count, 1.0);
  G_prime.assign(freq_count, 1.0);
  G_double_prime.assign(freq_count, 1.0);

  // Glassy response in a serial loop: kww_mid (kww.c) fills static caches on
  // first use, so it must not run in the parallel loop below.
  std::vector<double> gp_glass(freq_count), g2p_glass(freq_count);
  for (int fi = 0; fi < freq_count; ++fi){
    GStarGlass(freqs[fi], gp_glass[fi], g2p_glass[fi]);
  }

  #pragma omp parallel for schedule(static)
  for (int fi = 0; fi < freq_count; ++fi){

    const double freq = freqs[fi];
    double gp=0.0, g2p=0.0, ep=0.0, e2p=0.0;
    double gptmp=0.0, g2ptmp=0.0, eptmp=0.0, e2ptmp=0.0;

    gp=gp_glass[fi]; g2p=g2p_glass[fi]; // glassy response

    GStarRouse(freq, gptmp, g2ptmp, eptmp, e2ptmp); // unentangled Rouse
    gp+=gptmp; g2p+=g2ptmp;

    if(Entangled_Dynamics){
      
      GStarFastRouse(eff_arr_Rouse, freq, gptmp, g2ptmp); // In tube Rouse modes
      gp+=gptmp; g2p+=g2ptmp;
      GStarSlow(eff_arrays, freq, gptmp, g2ptmp, eptmp, e2ptmp);
      gp+=(1.0 - Rouse_wt)*gptmp; g2p+=(1.0 - Rouse_wt)*g2ptmp;

    }
    //double visc=G_0*tau_e*sqrt(gp*gp+g2p*g2p)/freq;


    omega[fi] = freq / tau_e;
    G_prime[fi] = gp * G_0;
    G_double_prime[fi] = g2p * G_0;
  }

  MasterCurve out;
  out.omega = omega;
  out.G_prime = G_prime;
  out.G_double_prime = G_double_prime;
  out.t_ar = t_ar;
  out.phi_ar = phi_ar;
  out.phi_ST_ar = phi_ST_ar;

// Print timing summary for G* components
  if (pyVerbose) {
    std::cout << "[Timing] Summation precalculations Rouse: "
              << std::chrono::duration<double, std::milli>(total_GstarRouse_precalc).count()
              << " ms" << std::endl;
    std::cout << "[Timing] Summation precalculations Slow: "
              << std::chrono::duration<double, std::milli>(total_GstarSlow_precalc).count()
              << " ms" << std::endl;

    
  }
  return out;
}
