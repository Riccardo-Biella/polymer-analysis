#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include <iostream>
#include <vector>
#include <cmath>

#include <vector>
#include <chrono>
#include <iostream>

#include "../include/LP2R.h"

namespace py = pybind11;

MasterCurve pyRunLP2R(LP2RInput input) {
    using namespace LP2R;
    int errval = LP2R::LP2R_main(input);
    return model;
}

std::vector<double> LP2R::LP2R_fit_wrapper (const std::vector<double> input, const OptionStruct opts) {
    // Convert input vector to LP2RInput structure
    LP2RInput lp2r_input;
    lp2r_input.FreqMin = opts.FreqMin;
    lp2r_input.FreqMax = opts.FreqMax;
    lp2r_input.FreqRatio = opts.FreqRatio;

    //Actual parameters 
    lp2r_input.M_kuhn = input[0];
    lp2r_input.M_e = input[1];
    lp2r_input.GN0 = input[2];
    lp2r_input.tau_e = input[3];
    lp2r_input.G_glass = input[4];
    lp2r_input.tau_glass = input[5];
    lp2r_input.beta_G = input[6];

    // Polymer blend composition
    lp2r_input.n_comp = opts.n_comp;
    lp2r_input.p_type = opts.p_type;
    lp2r_input.w_comp = opts.w_comp;
    lp2r_input.n_poly = opts.n_poly;
    lp2r_input.M_w = opts.M_w;
    lp2r_input.PDI = opts.PDI;

    // Verbositty - debug feature
    lp2r_input.pyVerbose = opts.verbose;

    // Run LP2R main function
    int errval = LP2R::LP2R_main(lp2r_input);

    // Extract G' and G" from the MasterCurve
    MasterCurve &model = LP2R::model;
    std::vector<double> Gstar;
    Gstar.reserve(model.G_prime.size() + model.G_double_prime.size()); // preallocate once
    Gstar.insert(Gstar.end(), model.G_prime.begin(), model.G_prime.end());
    Gstar.insert(Gstar.end(), model.G_double_prime.begin(), model.G_double_prime.end());
    return Gstar;
};

int LP2R::LP2R_main(LP2RInput input) {
    int errval = LP2R_Setup(input);
    int errval2 = entangled_dynamics();
    model = LP2R_CalcGStar(input);
    return errval + errval2;
};

int LP2R::LP2R_Setup(LP2RInput input) {
    pyVerbose = input.pyVerbose;

    // Clear polymer collection
    for (C_LPoly* ptr : LPoly) { delete ptr; }
    LPoly.clear();
    npoly = 0;
    Rouse_wt=0.0;
    Sys_MN=0.0; Sys_MW=0.0; Sys_PDI=1.0;
    Entangled_Dynamics=true;
    t_ar.clear(); phi_ar.clear(); phi_ST_ar.clear(); t_eq_ar.clear();

    // Initialize simulation variables
    phi_true=1.0;
    phi_ST=1.0;
    phi_rept=1.0;
    phi_eq=1.0;
    Psi_rept=1.0;

    LastReptationTime=1.0; 
    LastReptZ=1.0;

    supertube_activated=false; 
    AboveTauEFirst=false; 

    phi_ST_0=1.0;
    ST_activ_time=1.0;
    // Long-time maximum drop of phi_ST per time step; needed for the CR
    // activation logic in frac_unrelaxed.cpp. LP2R_Original computes this
    // in ReadRCFL.cpp:122 right after DtMult is parsed. Mirror that here.
    STmaxDrop=exp(-log(DtMult)/(2.0*Alpha));
    
    phi_eq_indx=0;

    /*
    Assigned at compile time for speed
    //Chemistry insensitive parameters
    Alpha = 1.0;
    

    t_CR_START=1.0;
    deltaCR=0.30;
    B_zeta=2.0;
    A_eq=2.0;
    B_eq=10.0;
    ret_pref=0.189;
    ret_pref_0=0.020;
    ret_switch_exponent=0.42;
    Rept_Switch_Factor=1.664;
    Rouse_Switch_Factor=1.5;
    Disentanglement_Switch=1.0;
    */
   
    cur_time=1.0e-3;  
    DtMult=1.02;
    Log_DtMult=std::log(DtMult);

    // Assign and do basic checks on frequencies (unchanged)
    FreqMin = input.FreqMin;
    FreqMax = input.FreqMax;
    FreqRatio = input.FreqRatio;
    //Switch frequencies around if necessary
    if(FreqMin > FreqMax){
    double tmp1=FreqMin; FreqMin=FreqMax;FreqMax=tmp1;
    }
    //Checks on frequencies
    if(FreqMin < 1.0e-32){
        if(pyVerbose){std::cout << "[pyLP2R][C][Info]: Too low FreqMin - resetting to 1.0e-32 " << std::endl;}
        FreqMin=1.0e-32;
    }
    if(FreqRatio < 1.000001){
        if(pyVerbose){std::cout << "[pyLP2R][C][Info]: Too low freqRatio - resetting to 1.01 " << std::endl;}
        FreqRatio=1.01;
    }

    //assign relaxation params 
    M_Kuhn = input.M_kuhn;
    M_e = input.M_e;
    N_e = M_e/M_Kuhn;
    G_0 = input.GN0;
    tau_e = input.tau_e;
    G_glass = input.G_glass;
    tau_glass = input.tau_glass;
    beta_glass = input.beta_G;
    
    //Rescaling -> temporarily disabled?
    //Why useful?
    //tau_glass /= tau_e;
    //G_glass=(G_glass - 1.250*G_0)/G_0;

    if (pyVerbose) {
        auto t_print_start = std::chrono::high_resolution_clock::now();
        std::cout << "[pyLP2R][C][Info]: Omega_min = " << FreqMin << ",  Omega_max = " << FreqMax << std::endl;
        std::cout << "[pyLP2R][C][Info]: M_Kuhn = " << M_Kuhn << ",   M_e = " << M_e << std::endl;
        std::cout << "[pyLP2R][C][Info]: GN0 = " << G_0 << ",   G_glass = " << G_glass << std::endl;
        std::cout << "[pyLP2R][C][Info]: tau_e = " << tau_e << ",   tau_glass = " << tau_glass << ",   beta_glass = " << beta_glass << std::endl;
        auto t_print_end = std::chrono::high_resolution_clock::now();
        auto print_ms = std::chrono::duration<double, std::milli>(t_print_end - t_print_start).count();
    }
    // Recreate the polymer state
    int num_comp = input.n_comp;
    std::vector<double> wtcomp = input.w_comp;
    // Normalize set of weights
    double wttot=0.0;
    for(int i=0; i<num_comp; i++){wttot+=wtcomp[i];}
    for(int i=0; i<num_comp; i++){wtcomp[i]/=wttot;}
    
    // Create and populate LPoly array -> initialize C_LPoly objects 
    int errval = 0;
    int na=0; double mwa=0.0, pdia=1.0;
    for(int i=0; i<num_comp; i++){
        if(errval == 0){ 
        switch(input.p_type[i]){
        case 0: 
            na = input.n_poly[i];
            mwa = input.M_w[i];
            pdia = input.PDI[i];
            GenLinLogNormal(na, mwa, pdia, wtcomp[i]);
            break;
        // Missing case 1: import from data file -> check original source code and reimplement
        default:
                errval=331; 
                return errval;
                break;
        }
        }
    }
    if(errval != 0){return errval;}

    // ensure that total weight adds up to one
    wttot=0.0;
    for(int i=0; i<npoly; i++){ wttot+=LPoly[i]->wt; };
    for(int i=0; i<npoly; i++){ LPoly[i]->wt/=wttot; };

    
    // identify chains that should not get entangled dynamics
    // Calculate molar mass moments
    int num_entangled=0;
    for(int i=0; i<npoly; i++){
        if(LPoly[i]->Z_chain< Rouse_Switch_Factor){
        LPoly[i]->relax_free_Rouse=true; 
        LPoly[i]->alive=false; 
        Rouse_wt+=LPoly[i]->wt;
        }
        else{num_entangled++;}

        //Calculate molar mass moments
        Sys_MN += LPoly[i]-> wt/LPoly[i]-> mass;
        Sys_MW += LPoly[i]-> wt * LPoly[i]-> mass;
    }
    Sys_MN=1.0/Sys_MN;
    Sys_PDI=Sys_MW/Sys_MN;
    
    if(pyVerbose){
        std::cout << "[pyLP2R][C][Info]: M_w = " << Sys_MW << ",   M_n = " << Sys_MN << ",   PDI = " << Sys_PDI << std::endl;
    }

    if(num_entangled == 0){Entangled_Dynamics=false;
        if(pyVerbose){
        std::cout << "[pyLP2R][C][Info]: The polymer system is treated as unentangled Rouse melt. " << std::endl; 
        }
    } else {
        Entangled_Dynamics=true;
    }
    // Add data for time zero in integration
    t_ar.push_back(0.0);
    phi_ar.push_back(1.0);
    phi_ST_ar.push_back(1.0);
    t_eq_ar.push_back(0.0);
    return 0;
}

int LP2R::entangled_dynamics(void) {
    //Entangled_dynamics
    auto t_ent_start = std::chrono::high_resolution_clock::now();

    if(Entangled_Dynamics){
        int nalive=0;
        nalive=time_step(0);
        while(nalive > 0){nalive=time_step(1);} 
    }
    auto t_ent_end = std::chrono::high_resolution_clock::now();
    auto ent_ms = std::chrono::duration<double, std::milli>(t_ent_end - t_ent_start).count();
    if (pyVerbose) {
    std::cout << "[pyLP2R][C][Timing] Calculating entangled dynamics: " << ent_ms << " ms" << (Entangled_Dynamics ? "" : " (skipped)") << std::endl;
    }
    return 0;
}
    

MasterCurve LP2R::LP2R_CalcGStar(LP2RInput input) {
    
    //LinRheology
    auto t_lin_start = std::chrono::high_resolution_clock::now();
    MasterCurve results = LinRheology();
    auto t_lin_end = std::chrono::high_resolution_clock::now();
    auto lin_ms = std::chrono::duration<double, std::milli>(t_lin_end - t_lin_start).count();
    
    if (pyVerbose) {
    std::cout << "[pyLP2R][C][Timing] LinRheology: " << lin_ms << " ms" << std::endl;
    }
    return results;
}


PYBIND11_MODULE(pyLP2R, m) {
    m.doc() = "LP2R in python with direct argument passing";

     // Expose the MasterCurve struct as a Python class
    py::class_<MasterCurve>(m, "MasterCurve")
        // Expose a default constructor so it can be created from Python
        .def(py::init<>())
        // Expose each member with read/write access
        .def_readwrite("omega", &MasterCurve::omega)
        .def_readwrite("G_prime", &MasterCurve::G_prime)
        .def_readwrite("G_double_prime", &MasterCurve::G_double_prime)
        .def_readwrite("t_ar", &MasterCurve::t_ar)
        .def_readwrite("phi_ar", &MasterCurve::phi_ar)
        .def_readwrite("phi_ST_ar", &MasterCurve::phi_ST_ar);

    // Expose the LP2RInput struct to Python as a class
    py::class_<LP2RInput>(m, "LP2RInput")
        // Expose a default constructor, allowing it to be created in Python like `LP2CInput()`
        .def(py::init<>())
        // Expose the primitive data members
        .def_readwrite("FreqMin", &LP2RInput::FreqMin)
        .def_readwrite("FreqMax", &LP2RInput::FreqMax)
        .def_readwrite("FreqRatio", &LP2RInput::FreqRatio)
        .def_readwrite("M_kuhn", &LP2RInput::M_kuhn)
        .def_readwrite("M_e", &LP2RInput::M_e)
        .def_readwrite("GN0", &LP2RInput::GN0)
        .def_readwrite("tau_e", &LP2RInput::tau_e)
        .def_readwrite("G_glass", &LP2RInput::G_glass)
        .def_readwrite("tau_glass", &LP2RInput::tau_glass)
        .def_readwrite("beta_G", &LP2RInput::beta_G)
        .def_readwrite("n_comp", &LP2RInput::n_comp)
        .def_readwrite("p_type", &LP2RInput::p_type)
        .def_readwrite("w_comp", &LP2RInput::w_comp)
        .def_readwrite("n_poly", &LP2RInput::n_poly)
        .def_readwrite("M_w", &LP2RInput::M_w)
        .def_readwrite("PDI", &LP2RInput::PDI)
        .def_readwrite("pyVerbose", &LP2RInput::pyVerbose);
    
    // Expose the main function
    m.def("run_lp2r", &pyRunLP2R, "Run LP2R with given input parameters");    
    
}