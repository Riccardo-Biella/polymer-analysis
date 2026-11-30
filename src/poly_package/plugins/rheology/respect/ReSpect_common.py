# This file comes from pyReSpect-freq (https://github.com/shane5ul/pyReSpect-freq),
# with changes for poly_package. Copyright (c) 2026 Sachin Shanbhag. MIT License:
# see the file LICENSE in this folder.
# If you use ReSpect in your research, cite: S. Shanbhag, Rheol. Acta (2020);
# S. Shanbhag, Macromol. Theory Simul. (2019); F. Takeh and S. Shanbhag, Appl. Rheol. (2013).
#
# July 2023: allowing for optional 2 additional columns to specify error in G' and G"
#
# last modified: Feb 2019
#

#
# Global Imports and Plot Settings
#

import numpy as np
import matplotlib.pyplot as plt

from scipy.interpolate import interp1d
from scipy.integrate import cumulative_trapezoid, quad
from scipy.optimize import nnls, minimize, least_squares

import time
import os

#
# Plotting preferences for ReSpect's internal diagnostic plots (only render
# when ``par['plotting']`` is True). Held in a module-level dict and applied
# locally via ``plt.rc_context`` from the ReSpect plotting blocks themselves,
# so importing this module no longer hijacks matplotlib's global state.
#
RESPECT_PLOT_RC = {
    'axes.labelsize': 28,
    'xtick.labelsize': 20,
    'ytick.labelsize': 20,
    'legend.fontsize': 20,
    'lines.linewidth': 2,
}

#
# Functions common to both discrete and continuous spectra
#

def readInput(fname='inp.dat'):
	"""Reads data from the input file (default = 'inp.dat')
	   and populates the parameter dictionary par"""
	
	par  = {}

	# read the input file
	for line in open(fname):

		li=line.strip()

		# if not empty or comment line; currently list or float
		if len(li) > 0 and not li.startswith("#" or " "):

			li = line.rstrip('\n').split(':')
			key = li[0].strip()
			tmp = li[1].strip()

			val = eval(tmp)

			par[key] = val		
			
	# create output directory if none exists
	if not os.path.exists("output"):
		os.makedirs("output")

			
	return par
	
def GetExpData(fname):

	"""Function: GetExpData(input)
	   Reads in the experimental data from the input file
	   Input:  fname = name of file that contains G(t) in 2 columns [t Gt]
	   Output: A n*1 vector "t", and a n*1 vector Gt"""
	   

	try:
		#Comment the appropriate version
		#data = np.loadtxt(fname, skiprows=4) #RepTate
		data = np.loadtxt(fname, skiprows=4, encoding='utf-8', usecols=(0,1,2)) #Rheowin, delimiter='\t'
		data=data[:,0:3]
		cols = data.shape[1]		# number of columns in data file

		# if only 3 columns, then set weights to 1.0
		if cols == 3:
			wo   = data[:,0]
			Gpo  = data[:,1]
			Gppo = data[:,2]
		else:
			wo   = data[:,0]
			Gpo  = data[:,1]
			Gppo = data[:,2]
			wG1  = data[:,3]
			wG2  = data[:,4]

	except OSError:
		print('*Error*: Gst data file is either not in the correct path, or incorrectly formatted')
		quit()

	#
	# any repeated "time" values
	#	
	wo, indices = np.unique(wo, return_index = True)
	Gpo         = Gpo[indices]
	Gppo        = Gppo[indices]
	if cols > 3:
		wG1 = wG1[indices]
		wG2 = wG2[indices]


	#
	# if three columns are provided then assume that the data is preprocessed
	# and it does not need any interpolation; 
	#
	# Sanitize the input by spacing it out. Using linear interpolation
	#
	if cols == 3:
		fp  =  interp1d(wo, Gpo, fill_value="extrapolate")
		fpp =  interp1d(wo, Gppo, fill_value="extrapolate")

		w   =  np.geomspace(np.min(wo), np.max(wo), 100)		
		Gp  =  fp(w)
		Gpp =  fpp(w)

		Gst =  np.append(Gp, Gpp)  # % Gp followed by Gpp (2n*1)

		return w, Gst, np.ones(len(Gst))
	else:
		return wo, np.append(Gpo, Gppo), np.append(wG1, wG2)


def GetDataFromRheologyAnalysis(w_in, Gp_in, Gpp_in):
    w_in = np.asarray(w_in, dtype=float)
    Gp_in = np.asarray(Gp_in, dtype=float)
    Gpp_in = np.asarray(Gpp_in, dtype=float)

    # ReSpect's residual divides by G*, so zero / non-finite moduli are fatal.
    # Single model components underflow to 0 far from their relaxation; crop
    # to the window where both moduli carry signal. The relative floor is far
    # below the dynamic range of measured data, which passes unchanged.
    floor = 1e-12 * max(np.nanmax(Gp_in), np.nanmax(Gpp_in))
    ok = (np.isfinite(w_in) & np.isfinite(Gp_in) & np.isfinite(Gpp_in)
          & (Gp_in > floor) & (Gpp_in > floor))
    if np.count_nonzero(ok) < 2:
        raise ValueError('GetDataFromRheologyAnalysis: fewer than 2 usable '
                         '(finite, positive) master-curve points')
    w_in, Gp_in, Gpp_in = w_in[ok], Gp_in[ok], Gpp_in[ok]

    fp = interp1d(w_in, Gp_in, fill_value='extrapolate')
    fpp =  interp1d(w_in, Gpp_in, fill_value="extrapolate")

    w   =  np.geomspace(np.min(w_in), np.max(w_in), 100)
    Gp  =  fp(w)
    Gpp =  fpp(w)

    Gst =  np.append(Gp, Gpp)  # % Gp followed by Gpp (2n*1)
	# Gst -> weigths -> can play with weigths
    return w, Gst, np.ones(len(Gst))


def getKernMat(s, w):
	"""furnish kerMat() which helps faster kernel evaluation, given s, w
	   Generates a 2n*ns matrix [(ws^2/1+ws^2) | (ws/1+ws)]'*hs, which can be 
	   multiplied with exp(H) to get predicted G*"""
	   
	ns          = len(s)
	hsv         = np.zeros(ns);

	hsv[0]      = 0.5 * np.log(s[1]/s[0])
	hsv[ns-1]   = 0.5 * np.log(s[ns-1]/s[ns-2])
	hsv[1:ns-1] = 0.5 * (np.log(s[2:ns]) - np.log(s[0:ns-2]))

	S, W        = np.meshgrid(s, w);
	ws          = S*W
	ws2         = ws**2
	
	return np.vstack((ws2/(1+ws2), ws/(1+ws2))) *hsv
		
def kernel_prestore(H, kernMat, *argv):
	"""
	     turbocharging kernel function evaluation by prestoring kernel matrix
		 Date    : 8/17/2018
		 Function: kernel_prestore(input) returns K*h, where h = exp(H)
		 
		 Same as kernel, except prestoring hs, S, and W to improve speed 3x.
		
		 outputs the 2n*1 dimensional vector K(H)(w) which is comparable to G* = [G'|G"]'
		 3/11/2019: returning Kh + G0
		 		
		 Input: H = substituted CRS,
		        kernMat = 2n*ns matrix [(ws^2/1+ws^2) | (ws/1+ws)]'*hs
		        	
	"""
	if len(argv) > 0:
		n = int(kernMat.shape[0]/2);
		G0v = np.zeros(2*n)
		G0v[:n] = argv[0]
	else:
		G0v = 0.
	
	return np.dot(kernMat, np.exp(H)) + G0v

