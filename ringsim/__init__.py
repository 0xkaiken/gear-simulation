"""ringsim: induction hardening of slewing-ring gears.

Phase 1: 3D heating and quench of one tooth gap, phase fractions, hardness
and hardened depth. Every result is UNCALIBRATED and shows trends only.
"""
import os

# The stress step makes many small matrix products; one thread each halves the time of a whole run. The equation solver (MKL) keeps all cores.
# It only takes effect when ringsim is imported before numpy.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

__version__ = "0.8.0"
LABEL = "uncalibrated, trend only"
