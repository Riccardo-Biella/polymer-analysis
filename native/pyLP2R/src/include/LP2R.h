#ifndef _LinLin_H_
#define _LinLin_H_
#include <iostream>
#include <fstream>
#include <sstream>
#include <vector>
#include <string>
#include <cmath>
#include <algorithm>

#include "struct.hpp"

/**
  *\file
  *\brief Define classes and namespaces
  */

/**
  * Agreegate class to hold information about a linear polymer
  */

class C_LPoly;

namespace LP2R {

  inline MasterCurve model;
  // Polymer parameters
  inline double M_Kuhn=1000; /**< Kuhn Molar mass */
  inline double M_e=5000; /**< Entanglement molar mass */
  inline double G_0=400000; /**< Plateau modulus */
  inline double tau_e=1e-5; /**< Entanglement time */
  inline double N_e = M_e/M_Kuhn; /**< N_e == M_e/M_Kuhn; Number of Kuhn beads in one entanglement */

  inline double G_glass=1e9; /**< Glassy modulus */
  inline double tau_glass=1e-9; /**< Glassy relaxation time */
  inline double beta_glass=0.46; /**< stretching exponent for glassy relaxation */

  // Chemistry independent model parameters
  static constexpr double Alpha = 1.0; /**< Dilution exponent */
  static constexpr double t_CR_START = 1.0; /**< Time (units of tau_e) below which no CR events are included 
                          * in the tube model.
                          * (faster events are accounted in the bare tube picture itself.) */
  static constexpr double deltaCR =0.30; /**< Fractional drop in tube constraints at CR events (in long polymers)*/
  static constexpr double B_zeta=2.0; /**< Proportionality constant relating friction coefficient to supertube fraction */
  static constexpr double A_eq=2.0; /**< Proportionality constant connecting "effective equilibrium time" and time to locally
                      equiilbiate in a certain supertube */
  static constexpr double B_eq=10.0; /**< Constant delaying equilibrium for fast CR events */
  static constexpr double ret_pref=0.189; /**< Constant in arm retraction formula ( \f$ \mathcal{C}_{a,\infty} \f$ )*/
  static constexpr double ret_pref_0=0.020; /**< Short-time prefactor for CLF (\f$ \mathcal{C}_{a,0} \f$ ) */
  static constexpr double ret_switch_exponent=0.42; /**< Exponent \f$ \epsilon_{a} \f$ determining how steeply
          CLF switches to long-time strength */
  static constexpr double Rept_Switch_Factor=1.664; /**< Constant deciding transition from CLF to reptation */
  static constexpr double Rouse_Switch_Factor=1.5; /**< Minimum number of bare entanglements to be considered entangled  ( \f$ Z_u \f$ )*/
  static constexpr double Disentanglement_Switch=1.0; /**< Number of entanglement in the supertube  below which chains relax by "disentanglement". */ 

  inline double cur_time=1.0e-3; /**< Read as Start_time from resource file, start of integration time */
  inline double DtMult=1.02; /**< Read as Time_ratio from resource file, ratio of consecutive discrete times */
  
  inline double Log_DtMult=std::log(DtMult); /**< Log(DtMult) */


  inline double FreqMin = 0.01; /**< Minimum frequency for dynamic rheology output */
  inline double FreqMax = 1e9; /**< Maximum frequency for dynamic rheology output */
  inline double FreqRatio = 1.5; /**< Multiplier ( >1 ) between subsequent freqencies for output */
    
  
  // Relaxation simulation variables
  inline double phi_true=1.0; /**< current unrelaxed fraction */
  inline double phi_ST=1.0; /**< current unrelaxed supertube fraction */
  inline double phi_rept=1.0; /**< related to the tube in which reptation is preferred currently*/
  inline double phi_eq=1.0; /**< related to tube in which CLF is possible */
  inline double Psi_rept=1.0; /**< Speed up factor for reptation by accessing fatter tube */

  inline bool supertube_activated = false; /**< (false) set to true during supertube relaxation */
  inline double phi_ST_0=1.0; /**< phi_ST just before supertube relaxation is activated */
  inline double ST_activ_time=1.0; /**< time at which current supertube relaxation is activated */
  inline bool AboveTauEFirst=false; /**< Start with false and set to true once t > t_CR_START */
  inline double STmaxDrop=1.0; /**< Long time maximum drop in phi_ST druing one time step. \n
                                STmaxDrop = exp(-log(DtMult)/(2.0*Alpha)) */


  // Calculations for the relaxation
  inline std::vector<double> t_ar; /**< Discrete times at which relaxation is tracked */
  inline std::vector<double> phi_ar; /**< unrelaxed fraction (as function of time) */
  inline std::vector<double> phi_ST_ar; /**< unrelaxed supertube fraction (as function of time) */
  inline std::vector<double> t_eq_ar; /**< equilibration time in current supertube */
  inline int phi_eq_indx=0; /**< index in \c t_eq_ar closest to the current time */
  inline double LastReptationTime=1.0; /**< Keep track of time at which some chain switched to reptation. \n
                                      Any subsequent molecules may not have reptation time smaller than this. */
  inline double LastReptZ=1.0; /**< Z_chain corresponding to the largest reptation time assigned so far */
  
  //

  // Polymer related variables
  inline std::vector<C_LPoly *> LPoly; /**< Polymer objects */
  inline int npoly=0; /**< Number of polymers */
  inline double Rouse_wt=0.0; /**< Weight fraction of chains that relax by free Rouse */
  inline double Sys_MN=0.0; /**< Number averaged molar mass of the blend */
  inline double Sys_MW=0.0; /**< Weight averaged molar mass of the blend */
  inline double Sys_PDI=1.0; /**< polydispersity index of the blend */
  inline bool Entangled_Dynamics=true; /**< true if polymers are entangled to begin with */
    
    
  inline bool pyVerbose=false;

  std::vector<double> LP2R_fit_wrapper (const std::vector<double> input, const OptionStruct opts);

  int LP2R_main(LP2RInput input);
  int LP2R_Setup(LP2RInput input);
  int entangled_dynamics(void);
  MasterCurve LP2R_CalcGStar(LP2RInput input);

  void GenLinLogNormal(const int n, const double mw, const double pdi, const double wtcomp);  

  //int parse_arg(int argc, char* argv[]);
  //void ReadRCFL(void);
  //int ReadInput(void);

  //int genPolyLin(std::fstream&);
  //double aaerfcc(const double x);

  //int GenLinGPC(std::string &fname, const double wtcomp);
  //int GenLinWt(std::string &fname, const double wtcomp);
  //void assign_FNMs(void);

  //std::istream& safeGetline(std::istream& is, std::string& t);
  //std::istream& readEquality(std::istream& is, std::string& sL, std::string& sR);

  // relaxation
  double GetPhiEq(void);
  void frac_unrelaxed(void);
  void try_reptate(const int np);
  void arm_retraction(const int np, const int indx);
  int time_step(const int indx);

  // Calculation of responses
  //void add_spectra_headers(std::fstream &fRh, std::fstream &fDi);
  void GStarGlass(const double w, double &gp, double &g2p);
  
  void GStarGlass2(const double w, double &gp, double &g2p);

  void GStarRouse(double freq, double &gRs, double &g2Rs, double &eRs, double &e2Rs);
  void GStarFastRouse(const EfficientArraysFastRouse &eff_array,const double w, double &gpf, double &g2pf);
  void GStarSlow(const EfficientArrays &eff_arrays, const double w, double &gp, double &g2p, double &ep, double &e2p);
  MasterCurve CalcGstar(void);

  //double CalcVisc(void);
  //void add_goft_headers(std::fstream &fRh);
  //double GoftRouse(const double t);
  //double GoftFast(const double t);
  //double GoftTube(const double t, double &muoft, double &Roft);
  //void Calc_goft(std::fstream &fRh);

  MasterCurve LinRheology(void);
};


class C_LPoly{
public:
  C_LPoly()=default;
  C_LPoly(const double M, const double W, const double  M_e) :
  mass(M), wt(W), Z_chain(M/M_e), t_FRouse(Z_chain*Z_chain) {}

  double mass=0.0; /**< molar mass of the polymer (g/mole) */
  double wt=0.0; /**< Weight fraction associated with the polymer in the ensemble */
  double Z_chain=0.0; /**< Number of entanglements in the chain. Z_chain=mass/M_e */
  double z=0.0; /**< Escaped number of entanglements from either ends of the chain at current time */

  bool alive=true; /**< Becomes false if the chain completely relaxes */
  bool relax_free_Rouse=false; /**< True for unentangled chains */

  bool rept_set=false; /**< Becomes true once further relaxation is assigned to be via reptation */
  double tau_d_0=1.0e22; /**< Reptation time for the zeroth mode; initialized to a large number */
  double Z_rept=0.0; /**< Amount of chain that should relax by reptation */
  double rept_wt=0.0; /**< Weight associated with reptation */
  int p_max=0; /**< Highest reptation mode */
  int p_next=0; /**< Next available reptation mode */

  double t_FRouse; /**< Relaxation time by free Rouse relaxation (Z_chain^2) tau_e */
};


/**
  * \brief Class to hold and retrieve partial sums of the form 1/p^2 \n
  *
  * Explicitly sum 1/p^2 till 1/499^2  \n
  * Higher terms are added as integrals as required. \n
  * Function call operator is overloaded to return partial sums
  */

class InvSqSum{ // sum(1/p^2)
double psum[500];
public:
  
  InvSqSum(){
   psum[0]=0.0; psum[1]=1.0;
   for(int i=2; i<500; i++){psum[i]=psum[i-1]+1.0/((double) (i*i));}
  }
  
  double intg_psum(int n1, int n2){
   double n1d=((double) n1); double n2d=((double) n2);
   double n1dsq=n1d*n1d; double n2dsq=n2d*n2d;
   double val=1.0/n1d - 1.0/n2d + 0.50*(1.0/n1dsq + 1.0/n2dsq);
     val+=(1.0/(n1d*n1dsq) - 1.0/(n2d*n2dsq))/6.0;
     return val;
  }
  
  double operator()(int Z){
     if(Z < 500){return psum[Z];}
     else{ return psum[499]+intg_psum(500,Z);}
  }
  
  double operator()(int Z1, int Z2){
      double s1, s2;
      if(Z1 <= 500){s1=psum[Z1-1];}
      else{s1=psum[499]+intg_psum(500,Z1-1);}
      if(Z2 < 500){s2=psum[Z2];}
      else{s2=psum[499]+intg_psum(500,Z2);}
      return s2-s1;
    }

};

#endif
