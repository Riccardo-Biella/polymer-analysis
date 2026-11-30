/**
  * \file
  * \brief Internal Rouse and longitudinal modes (in units of G0)
  * \param [in] w Frequency
  * \param [out] gpf Internal Rouse and longitudinal mode contribution to G'
  * \param [out] g2pf Internal Rouse and longitudinal mode contribution to G"
  */
#include "../include/LP2R.h"
void LP2R::GStarFastRouse(const EfficientArraysFastRouse &eff_array, double w, double &gpf, double &g2pf)
{

  
  gpf=g2pf=0.0;

  double gp,g2p;

  const double w2=w*w;
  
  int zi=1;

  for(int i1=0; i1<npoly; i1++){
    if(!eff_array.relax_mask[i1]){
      const double zz = eff_array.zz[i1];
      const double wt = eff_array.wt[i1];
      const int zi = eff_array.zi[i1];
      const int max_term = eff_array.max_term[i1];
      const size_t off = eff_array.offsets[i1];
      
      gp=g2p=0.0;

      // max_term is the last mode index (see CalcGstar.cpp)
      for (int p = 1; p <= max_term; ++p) {
      const double tv2 = eff_array.tv2_flat[off + p];
      const double tv4 = eff_array.tv4_flat[off + p];
      if (p < zi) {
        const double denom = w2 + tv4;
        gp += 1.0 / denom;
        g2p += tv2 / denom;
      } else {
        const double denom = w2 + 4.0 * tv4;
        const double inv = 1.0 / denom;
        gp += 5.0 * inv;
        g2p += 10.0 * tv2 * inv;
      }
    }

    const double scale = wt / (4.0 * zz);
    
    gpf+=w2*gp*scale;
    g2pf+=w*g2p*scale;

    }
  }
}
