import math
import pytest
from klayout_power_switch_extractor.core.physics import (
    validate_physics,
    calculate_temperature_adjusted_rho,
    effective_channel_resistance,
    calculate_geometry_scaled_channel_resistance,
)

def test_validate_physics_valid():
    rho, thick, v = validate_physics(1.7e-8, 0.5, 1.2)
    assert rho == 1.7e-8
    assert thick == 0.5
    assert v == 1.2

def test_validate_physics_invalid():
    with pytest.raises(ValueError):
        validate_physics(-1.0, 0.5, 1.0)
    with pytest.raises(ValueError):
        validate_physics(1.7e-8, 0.0, 1.0)
    with pytest.raises(ValueError):
        validate_physics(1.7e-8, 0.5, -0.1)

def test_temperature_adjusted_rho():
    rho_20 = 1.7e-8
    # At 20 C, should equal nominal rho_20
    assert calculate_temperature_adjusted_rho(rho_20, 20.0, 0.0039) == pytest.approx(rho_20)
    # At 100 C, should increase
    rho_100 = calculate_temperature_adjusted_rho(rho_20, 100.0, 0.0039)
    assert rho_100 > rho_20
    assert rho_100 == pytest.approx(rho_20 * (1.0 + 0.0039 * 80.0))

def test_effective_channel_resistance():
    # Linear region scaling: Vgs > Vth
    r_on = effective_channel_resistance(
        ron_at_vref=100.0,
        vgs=1.5,
        vref=1.5,
        vth=0.4,
        temp_c=20.0,
    )
    assert r_on == pytest.approx(100.0)

    # When Vgs drops closer to Vth, Ron increases
    r_higher = effective_channel_resistance(
        ron_at_vref=100.0,
        vgs=0.95,
        vref=1.5,
        vth=0.4,
        temp_c=20.0,
    )
    assert r_higher > 100.0

    # Below threshold -> infinite resistance (OFF)
    assert effective_channel_resistance(100.0, 0.3, 1.5, 0.4) == float("inf")


def test_calculate_geometry_scaled_channel_resistance():
    r_finger, r_total = calculate_geometry_scaled_channel_resistance(
        drawn_w_um=100.0,
        drawn_l_um=0.13,
        finger_count=10,
        vgs=1.35,
        r_sheet_channel_ref=4786.15,
        vth=0.40,
        vref=1.35,
        temp_c=20.0,
        alpha_device=0.0035,
    )
    # 10 fingers of 10um each -> R_finger = 4786.15 * 0.13 / 10.0 = 62.22 Ohm
    assert r_finger == pytest.approx(62.22, rel=1e-2)
    # 10 fingers in parallel -> R_total = 62.22 / 10 = 6.222 Ohm
    assert r_total == pytest.approx(6.222, rel=1e-2)

    # Missing dimension raises ValueError
    with pytest.raises(ValueError):
        calculate_geometry_scaled_channel_resistance(
            drawn_w_um=0.0,
            drawn_l_um=0.13,
            finger_count=10,
            vgs=1.35,
            r_sheet_channel_ref=4786.15,
            vth=0.40,
            vref=1.35,
        )

