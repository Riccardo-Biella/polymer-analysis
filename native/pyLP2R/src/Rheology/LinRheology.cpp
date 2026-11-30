#include "../include/LP2R.h"

/**
  * \file
  * \brief Calculate relaxation spectra (and possibly time relaxation)
  * 
  */

MasterCurve LP2R::LinRheology(void)
{ 


  MasterCurve gstar = CalcGstar();

  return gstar;

}
