#include "../include/LP2R.h"
/** \file
  *\brief relaxation from contour length fluctuation
  *
  * \param[in] np Index for polymer relaxing by CLF
  * \param[in] indx Set to zero at first call when z=0 (avoid division by zero)
  */
void LP2R::arm_retraction(const int np, const int indx)
{
  //CLF_pref -> eq. 37 in paper
  double CLFpref = ret_pref_0 + (ret_pref - ret_pref_0)/(1.0 + exp(-ret_switch_exponent*(log(cur_time)))); 
  double dz=0.0;
  
  if(indx == 0){ 
    // first call; z=0
    dz=sqrt(2.0*CLFpref*sqrt(cur_time));
    LPoly[np]->z=dz;
  } else {
    double z0=LPoly[np]->z;
    // Eq. 27 in paper -> how many entanglements are relaxed by CLF
    dz=0.50*CLFpref*sqrt(cur_time/pow(phi_eq, Alpha))*Log_DtMult/(z0*sqrt(Psi_rept));     

    if(dz > (0.50*LPoly[np]->Z_chain - LPoly[np]->z)) { 
      // Half of chain entangl. have been relaxed 
      // Some chains may end up here at the interface of reptation and disentanglement
      dz=0.50*LPoly[np]->Z_chain - LPoly[np]->z;
      LPoly[np]->alive=false; // Treat them as disentanglement
      
      /*if(OutTermRelaxPathways){ 
        if(OutputFormat == "CSV"){
          f_trelax<< np << CSVdelimiter << LPoly[np]->wt << CSVdelimiter << LPoly[np]->mass << CSVdelimiter 
                  << cur_time*tau_e << CSVdelimiter 
                  << "2" << CSVdelimiter << phi_ST << CSVdelimiter << Psi_rept << std::endl;
        } else {
          f_trelax<< np << " " << LPoly[np]->wt << " " << LPoly[np]->mass << " " << cur_time*tau_e << " " 
                  << "2" << " " << phi_ST << " " << Psi_rept << std::endl;
        }
      } */// Output printing
    }
    LPoly[np]->z=z0+dz;
  }
}

