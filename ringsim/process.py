"""Process settings with units and valid ranges."""
from dataclasses import dataclass, asdict, fields

# name: (unit, low, high)
RANGES = dict(frequency=("kHz", 1, 400), coil_power=("kW", 0.5, 500), efficiency=("-", 0.05, 1),
              target_temperature=("C", 800, 1250), power_limit=("kW", 0.5, 500), coil_length=("mm", 3, 100),
              air_gap=("mm", 0.3, 10), scan_speed=("mm/s", 0.3, 50), heat_up_time=("s", 0.2, 120), start_dwell=("s", 0, 60), end_dwell=("s", 0, 60),
              end_reduction_length=("mm", 0, 100), end_power_factor=("-", 0, 1), root_weight=("-", 0, 3),
              flank_weight=("-", 0, 3), coverage=("-", 0.2, 1), end_clearance=("mm", 0, 50),
              quench_distance=("mm", 0, 100), quench_length=("mm", 3, 300), quench_htc=("W/m2K", 100, 60000),
              quench_temperature=("C", 5, 80), end_quench_delay=("s", 0, 30), end_quench_time=("s", 1, 600),
              air_htc=("W/m2K", 0, 200), emissivity=("-", 0, 1), initial_temperature=("C", 0, 600),
              initial_grain=("um", 2, 100))


@dataclass
class Process:
    """Defaults are PLACEHOLDERS chosen inside published ranges, not a recipe."""
    control: str = "temperature"        # "temperature": hold the peak surface temperature; "power": fixed coil power
    frequency: float = 10.0
    target_temperature: float = 950.0
    coil_power: float = 30.0
    efficiency: float = 0.7             # heat in the steel / power at the coil
    power_limit: float = 60.0           # at the coil, used in temperature control
    coil_length: float = 20.0
    air_gap: float = 2.0                # sets the axial fringe of the heated zone only
    scan_speed: float = 3.0
    heat_up_time: float = 3.0           # s, ramp to full temperature (or power) with the coil at the start
    start_dwell: float = 1.0            # s at full heat before the scan moves
    end_dwell: float = 2.0              # s at the last position before power off
    end_reduction_length: float = 0.0
    end_power_factor: float = 1.0
    root_weight: float = 1.3            # relative surface power on the root
    flank_weight: float = 1.0           # relative surface power on the flanks
    coverage: float = 0.85              # heated share of the profile, root centre to tip corner
    end_clearance: float = 2.0          # coil to blocking flange
    quench_distance: float = 15.0       # coil edge to start of spray
    quench_length: float = 40.0
    quench_htc: float = 5000.0
    quench_temperature: float = 25.0
    end_quench_delay: float = 1.0       # power off to full-length spray
    end_quench_time: float = 60.0
    air_htc: float = 20.0
    emissivity: float = 0.8
    initial_temperature: float = 25.0
    initial_grain: float = 10.4

    def __post_init__(self):
        if self.control not in ("temperature", "power"):
            raise ValueError("control must be 'temperature' or 'power'")
        for k, (u, lo, hi) in RANGES.items():
            v = getattr(self, k)
            if not lo <= v <= hi:
                raise ValueError(f"{k} = {v} {u} is outside {lo} to {hi} {u}")

    def as_dict(self): return asdict(self)
