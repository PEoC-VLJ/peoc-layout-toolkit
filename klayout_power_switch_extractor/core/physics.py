"""Physical constants, material resistance adjustments, and sanity checks."""
import math

def validate_physics(rho_ohm_m: float, thickness_um: float, voltage: float = 1.0) -> tuple[float, float, float]:
    """Validate physical inputs for finite and strictly positive values."""
    rho, thick, v = float(rho_ohm_m), float(thickness_um), float(voltage)
    if not all(math.isfinite(x) for x in (rho, thick, v)) or rho <= 0 or thick <= 0 or v <= 0:
        raise ValueError("Resistivity (rho_ohm_m), thickness (thickness_um), and applied voltage must be finite and positive.")
    return rho, thick, v


def calculate_temperature_adjusted_rho(
    rho_at_20c: float,
    temp_c: float = 20.0,
    temp_coeff_alpha: float = 0.0039,
) -> float:
    """Calculate linear temperature-adjusted electrical resistivity (Ohm*m).
    
    rho(T) = rho_20 * (1 + alpha * (T - 20))
    """
    rho0, temp, alpha = float(rho_at_20c), float(temp_c), float(temp_coeff_alpha)
    if not all(math.isfinite(x) for x in (rho0, temp, alpha)) or rho0 <= 0 or alpha < 0:
        raise ValueError("Physical parameters must be finite with rho0 > 0 and alpha >= 0.")
    factor = 1.0 + alpha * (temp - 20.0)
    if factor <= 0:
        raise ValueError(f"Non-physical temperature factor ({factor:.4f}) resulting from temperature {temp} C.")
    return rho0 * factor


def effective_channel_resistance(
    ron_at_vref: float,
    vgs: float,
    vref: float,
    vth: float,
    temp_c: float = 20.0,
    alpha_device: float = 0.0,
) -> float:
    """Analytical first-order compact MOSFET channel resistance model.
    
    R_channel(Vgs, T) = R_ref * ((Vref - Vth) / (Vgs - Vth)) * (1 + alpha * (T - 20))
    """
    vals = [float(v) for v in (ron_at_vref, vgs, vref, vth, temp_c, alpha_device)]
    if not all(math.isfinite(x) for x in vals) or vals[0] <= 0 or vals[2] <= vals[3] or vals[5] < 0:
        raise ValueError("Provide positive R_on, Vref > Vth, and non-negative temperature coefficient.")
    r_ref, gate, reference, threshold, temp, alpha = vals
    factor = 1.0 + alpha * (temp - 20.0)
    if factor <= 0:
        raise ValueError("Non-physical device temperature factor.")
    if gate <= threshold:
        return float("inf")  # OFF state
    return r_ref * ((reference - threshold) / (gate - threshold)) * factor


def calculate_geometry_scaled_channel_resistance(
    drawn_w_um: float,
    drawn_l_um: float,
    finger_count: int,
    vgs: float,
    r_sheet_channel_ref: float,
    vth: float,
    vref: float,
    temp_c: float = 20.0,
    alpha_device: float = 0.0,
) -> tuple[float, float]:
    """Calculate single-finger and total multi-finger intrinsic channel resistance.

    Note on Calibration:
        r_sheet_channel_ref, vth, and vref must be provided dynamically from the technology
        profile configuration or calibration metadata. No hardcoded magic constants are assumed.
        These parameters represent an empirical fit to characterization curves rather than an
        ab initio predictive simulation.

    Returns:
        (r_finger_ohm, r_channel_total_ohm)
    """
    if drawn_w_um <= 0 or drawn_l_um <= 0 or finger_count <= 0:
        raise ValueError("Transistor dimensions (W, L) and finger count must be positive.")
    if r_sheet_channel_ref <= 0 or vref <= vth:
        raise ValueError("r_sheet_channel_ref must be positive and vref must exceed vth.")
    w_finger = drawn_w_um / finger_count
    nominal_r_finger = r_sheet_channel_ref * (drawn_l_um / w_finger)
    r_finger = effective_channel_resistance(
        ron_at_vref=nominal_r_finger,
        vgs=vgs,
        vref=vref,
        vth=vth,
        temp_c=temp_c,
        alpha_device=alpha_device,
    )
    r_total = r_finger / finger_count if math.isfinite(r_finger) else float("inf")
    return r_finger, r_total

