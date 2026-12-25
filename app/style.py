"""Colours and settings shared by the printed figures."""
from matplotlib.colors import LinearSegmentedColormap

STEEL = LinearSegmentedColormap.from_list("steel", ["#4a5663", "#41707f", "#389091", "#5cb189", "#a6cb70", "#f0dd66", "#fff7c9"])
RC = {"font.size": 9, "axes.titlesize": 9.5, "axes.labelsize": 8.5, "xtick.labelsize": 8, "ytick.labelsize": 8, "legend.fontsize": 8, "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": "#8a949e", "legend.frameon": False,
      "axes.titlelocation": "left", "axes.grid": True, "grid.color": "#e8ecf0", "axes.axisbelow": True, "savefig.dpi": 200, "font.family": "DejaVu Sans"}
