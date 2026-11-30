#include "../include/LP2R.h"
/** \file
  * \brief update relaxation by one time step
  * \param[in] indx set to zero for first call
  * \return number of chains still trapped in old tubes
  */
int LP2R::time_step(const int indx)
{

  //Update the cur_time with DtMult
  if(indx != 0){cur_time*=DtMult;}

  for(int i=0; i<npoly; i++){
    //Check if polymer is alive (not relaxed)
    if(LPoly[i]->alive){
      if(!LPoly[i]->rept_set){arm_retraction(i, indx);} //CLF retraction of arm
      if(LPoly[i]->alive && (cur_time > 1.0)){try_reptate(i);} //Reptation relax of arm
    }
    //If it did not reptate (is still alive)
    if(LPoly[i]->alive){
      if( LPoly[i]->Z_chain*pow(phi_ST,Alpha) < Disentanglement_Switch){
        LPoly[i]->z=0.50*LPoly[i]->Z_chain; 
        LPoly[i]->alive=false; 
        /*if(OutTermRelaxPathways){
          if(OutputFormat == "CSV"){
            f_trelax << i << CSVdelimiter << LPoly[i]->wt << CSVdelimiter << LPoly[i]->mass << CSVdelimiter 
                    << cur_time*tau_e << CSVdelimiter << "2" << CSVdelimiter << phi_ST << CSVdelimiter << Psi_rept << std::endl;
          } else {
            f_trelax << i << " " << LPoly[i]->wt << " " << LPoly[i]->mass << " " << cur_time*tau_e << " " 
                    << "2" << " " << phi_ST << " " << Psi_rept << std::endl;
          }
        }*/
      }
    }
  }

  frac_unrelaxed(); //Out -> t_ar, phi_ST_ar, phi_AT
  
  /*if(OutPhiPhiST){
    if(OutputFormat == "CSV"){
    f_phi << cur_time*tau_e << CSVdelimiter << phi_true << CSVdelimiter << phi_ST << CSVdelimiter 
          << phi_eq << CSVdelimiter << phi_rept << CSVdelimiter << Psi_rept << std::endl; 
    } else { 
      f_phi << cur_time*tau_e << " " << phi_true << " " << phi_ST << " " 
                << phi_eq << " " << phi_rept << " " << Psi_rept << std::endl; 
    }
  } */

  // Calculate chains that are still alive
  int nalive=0;
  for(int i=0; i<npoly; i++){
    if(LPoly[i]->alive){nalive++;}}
  return nalive;
  }
