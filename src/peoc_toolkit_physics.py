"""Source-traced physical properties for PEoC v0.1.9.

Source values are published *specification measurements*, not guaranteed
values for an arbitrary fabricated circuit. Channel MOS parameters remain
USER INPUTS. IHP SG13G2 has no implicit GF180 constants.
"""
import math

GF180_M1 = {
    'technology': 'GF180MCU', 'layer': '34/0', 'name': 'Metal1',
    'sheet_resistance_ohm_sq': {'min': 0.076, 'typ': 0.090, 'max': 0.104},
    'tempco_per_K': 0.0033,
    'temperature_reference_C': 20.0,
    'contact_M1_Nplus_ohm_per_contact_typ': 6.3,
    'via1_ohm_per_via_typ': 4.5,
    'sheet_source': 'https://gf180mcu-pdk.readthedocs.io/en/latest/analog/spice/elec_specs/elec_specs_5_1.html',
    'tempco_source': 'https://gf180mcu-pdk.readthedocs.io/en/latest/analog/spice/elec_specs/elec_specs_5_7.html',
    'contact_source': 'https://gf180mcu-pdk.readthedocs.io/en/latest/analog/spice/elec_specs/elec_specs_5_2.html',
}

MODEL_NOTES = {
    'GF180MCU': '3.3V / 6V FETs have foundry BSIM4 model families. Not loaded by this version.',
    'IHP SG13G2': 'IHP 130 nm BiCMOS MOS models use PSP 103.6; GF180 metal values must not be reused. Their compact models are not loaded by this version.',
}


def equivalent_bulk_rho(rsq_ohm_sq, thickness_um):
    """Rsheet = rho / t, with thickness in microns."""
    r, t = float(rsq_ohm_sq), float(thickness_um)
    if not (math.isfinite(r) and math.isfinite(t)) or r <= 0 or t <= 0:
        raise ValueError('Positive finite sheet resistance and thickness required.')
    return r * t * 1e-6


def adjusted_sheet_resistance(rsq_ref, temp_c, alpha, reference_c=20.0):
    result = float(rsq_ref) * (1 + float(alpha) * (float(temp_c) - float(reference_c)))
    if not math.isfinite(result) or result <= 0:
        raise ValueError('Nonphysical temperature-adjusted sheet resistance.')
    return result


def calibration_metadata(technology, mode, thickness_um, temp_c=20., rsq=None):
    if mode == 'GF180_spec':
        if technology != 'GF180MCU':
            raise ValueError('GF180 material specification cannot be applied to a different PDK.')
        return {
            'metal_property_mode': 'GF180 specification, nominal statistical sheet resistance (not wafer calibration)',
            'sheet_resistance_20C_ohm_sq': GF180_M1['sheet_resistance_ohm_sq']['typ'],
            'sheet_resistance_at_T_ohm_sq': adjusted_sheet_resistance(0.09, temp_c, 0.0033),
            'metal_temperature_coefficient_per_K': 0.0033,
            'effective_rho_20C_ohm_m': equivalent_bulk_rho(0.09, thickness_um),
            'sources': [GF180_M1['sheet_source'], GF180_M1['tempco_source']],
            'model_class': 'linear resistor network; input channel RON not foundry-extracted',
            'not_included': ['contact resistance', 'via resistance', 'semiconductor channel field',
                             'self heating', 'package parasitics'],
        }
    return {'metal_property_mode': 'user-provided rho, not PDK-calibrated',
            'sheet_resistance_20C_ohm_sq': rsq,
            'sources': [], 'model_class': 'linear resistor network; input channel RON not foundry-extracted'}
