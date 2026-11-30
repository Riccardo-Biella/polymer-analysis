#include "../include/LP2R.h"

#include <chrono>
#include <cmath>
/**
  *\file
  *\brief Tube relaxation part of relaxation
  *
  * Given some frequency w, returns G'(w), G"(w), epsilon'(w), epsilon"(w)
  *
  * Assume G(t)/G_0 = mu(t) R(t), with mu and R determined by exponential
  * weighted integral of changes in phi and phi_ST
  *
  * R(t) is slowly relaxing. Extend R(t) to infinity analytically.
  *
  * Dielectric relaxation is considered to be proportional to mu(t)
  */


/**
  * \brief analytical result from extending R(t) to time infinity.
  *
  * \param[in] tk : discrete time interval at which contribution from the integral is sought.
  * \param[in] td : time at which mu(t) first goes to zero
  * \param[in] w : frequency
  * \param[out] rint1 : int( (a+x)/((a+x)^2 + b x^2) dx/sqrt(x), x=1..inf); I2(a,b) in Eqn B6 in the manuscript
  * \param[out] rint2 : int( sqrt(x)/((a+x)^2 + b x^2) dx, x=1..inf); I1(a,b) in Eqn B7 in the manuscript
  */

void symbint(const double tk, const double td, const double w, double &rint1, double &rint2)
{
  double a=tk/td; 
  double b=w*w*tk*tk;
  double alpha=sqrt(1.0+b);
  double beta=sqrt(1.0+alpha);
  double gamma=sqrt(a*(alpha-1.0));
  double delta=sqrt(a*(alpha+1.0));
  double rt2=sqrt(2.0);

  double t1=log((rt2*gamma + a + alpha)/(a+alpha - rt2*gamma));
  double t2=atan(2.0*rt2*alpha*delta/(delta*delta + gamma*gamma - 2.0*alpha*alpha));

  rint1=-gamma*beta*t1 - 2.0*sqrt(a)*(1.0+alpha)*t2;
  rint2=beta*gamma*(1.0+alpha)*t1/b - 2.0*sqrt(a)*t2;
  t1=1.0/(2.0*rt2*alpha*beta*a);
  rint1*=t1;
  rint2*=t1;
}


/**
  * \brief Calculate tube escape contrubution to relaxation moduli
  *
  *
  * \param[in] w : frequency at which result is required
  * \param[out] gp : elastic modulus G'
  * \param[out] g2p : viscous modulus G"
  * \param[out] ep : dielectric storage modulus epsilon'
  * \param[out] e2p : dielectric loss modulus epsilon"
  */
void LP2R::GStarSlow(const EfficientArrays &eff_arrays, const double w, double &gp, double &g2p, double &ep, double &e2p)
{
  gp=g2p=0.0;

  const double wsq=w*w;

  
  auto t1 = std::chrono::high_resolution_clock::now();

  const int n = eff_arrays.n;
  const auto &t_vec = eff_arrays.t_vec;
  const auto &tkm = eff_arrays.tkm;
  const auto &dphi_k = eff_arrays.dphi_k;
  const auto &phi_st_vec = eff_arrays.phi_st_vec;
  const auto &dphidphi_st = eff_arrays.dphidphi_st;

  auto t2 = std::chrono::high_resolution_clock::now();

  double gp_sum = 0.0;
  double g2p_sum = 0.0;
  

  
  for (int k=1; k<n; ++k) {
    for (int m=1; m<n; ++m) {
      const double dphidphi_st_val   = dphidphi_st[k*n + m];
      const double tkm_val = tkm[k*n+m];

      const double denom = 1.0 + wsq*tkm_val*tkm_val;
      const double tv = tkm_val/denom;
      const double common_factor = tv*dphidphi_st_val;

      gp_sum  += common_factor*tkm_val; 
      g2p_sum += common_factor;
    }
  }

  auto t3 = std::chrono::high_resolution_clock::now();

  // Part 2: O(n) tail term per k (cannot be collapsed with part 1)
  const double phi_ST_ar_alpha = pow(phi_st_vec[n-1], Alpha);
  
  double gp_tail = 0.0;
  double g2p_tail = 0.0;
  
  for (int k=1; k<n; ++k) {
    const double dphi = dphi_k[k];
    const double tk   = t_vec[k];

    double rint1, rint2;
    symbint(tk, t_vec[n-1], w, rint1, rint2);

    rint1 *= 0.5 * phi_ST_ar_alpha;
    rint2 *= 0.5 * phi_ST_ar_alpha;

    gp_tail  += rint2*tk*tk*dphi;
    g2p_tail += rint1*tk*dphi;
    // epsilon terms are disabled in this binding
  }

  auto t4 = std::chrono::high_resolution_clock::now();
  std::chrono::duration<double>diff1 = t2 - t1;
  std::chrono::duration<double>diff2 = t3 - t2;
  std::chrono::duration<double> diff3 = t4 - t3;

  if (false) 
  {
  std::cout << "[Timing] GStarSlow precompute differences: "
            << std::chrono::duration<double, std::milli>(diff1).count()
            << " ms" << std::endl;
  std::cout << "[Timing] GStarSlow main double loop: "
            << std::chrono::duration<double, std::milli>(diff2).count()
            << " ms" << std::endl;
  std::cout << "[Timing] GStarSlow tail loop: "
            << std::chrono::duration<double, std::milli>(diff3).count()
            << " ms" << std::endl;
  }

  gp  = (gp_sum  + gp_tail) * wsq;
  g2p = (g2p_sum + g2p_tail) * w;
  
}

