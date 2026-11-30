#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include "kww.c"
#include <vector>
// kww.c
// Wuttke, Algorithms 5, 604-628 (2012), doi:10.3390/a5040604
extern "C" {
double kwws(const double, const double); 
double kwwc(const double, const double);
           }


/**
  * Glassy contribution to G' and G" 
  *
  * Used kww.c from Wuttke, Algorithms 5, 604-628 (2012), doi:10.3390/a5040604
  *
  * \param[in] w frequency of interest
  * \param[out] gp Glassy contribution in storage modulus G'(w) 
  * \param[out] g2p Glassy contribution in loss modulus G"(w) 
  */

std::vector<double> pyKWW(const std::vector<double> w, const double A, const double tau, const double beta)
{

const int lenw = w.size();

std::vector<double> gstar(2*lenw, 0.0);

#pragma omp parallel for
for (int i=0; i<w.size(); i++) {
  const double omega = w[i]*tau;

  const double gp= A * omega * kwws(omega,beta);
  const double g2p=A*  omega * kwwc(omega,beta);

  gstar[i] = gp;
  gstar[i+lenw] = g2p;
}

return gstar;

}

PYBIND11_MODULE(pyKWW, m) {
  m.doc() = "LP2R in python with direct argument passing";

  m.def("pyKWW", &pyKWW, "Glassy contribution to G' and G'' (Wuttke KWW)");
}



