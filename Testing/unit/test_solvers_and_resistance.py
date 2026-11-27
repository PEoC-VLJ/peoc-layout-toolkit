import pytest
from klayout_power_switch_extractor.geometry.rasterizer import grid_from_mask, build_finger_topology
from klayout_power_switch_extractor.resistance.sheet import solve_sheet_resistance
from klayout_power_switch_extractor.resistance.transistor import solve_device_ron

def test_sheet_resistance_analytic_square():
    # A square sheet of NxN pixels with uniform resistivity rho and thickness t
    # Theoretical sheet resistance R_square = rho / t
    rho = 1.7e-8  # Copper ~1.7e-8 Ohm*m
    thickness_um = 1.0  # 1 um = 1e-6 m
    # R_theoretical = 1.7e-8 / 1e-6 = 0.017 Ohm / square
    r_theoretical = rho / (thickness_um * 1e-6)

    # 10x10 square grid
    mask = [[True] * 10 for _ in range(10)]
    grid = grid_from_mask(mask, step_um=0.5)

    result = solve_sheet_resistance(
        grid=grid,
        resistivity_ohm_m=rho,
        thickness_um=thickness_um,
        positive_electrode="left",
        negative_electrode="right",
        voltage=1.0,
    )

    assert result.r_total_ohm > 0
    # On a discrete 10x10 grid with node conductances, the numerical result is within ~10% of continuous R_sq
    assert abs(result.r_total_ohm - r_theoretical) / r_theoretical < 0.15
    assert result.power_W == pytest.approx(result.voltage_applied_V * result.current_A)

def test_solve_device_ron_multi_finger():
    # 2 separate islands linked by 1 channel finger
    mask = [
        [True, True, False, True, True],
        [True, True, False, True, True],
        [True, True, False, True, True],
    ]
    grid = grid_from_mask(mask, step_um=0.2)
    topology = build_finger_topology(mask, source_parity=1)

    r_finger = 50.0  # 50 Ohm channel
    result = solve_device_ron(
        grid=grid,
        topology=topology,
        resistivity_ohm_m=1.7e-8,
        thickness_um=0.5,
        ron_finger_ohm=r_finger,
        vds=0.1,
    )

    assert result.r_total_ohm > 0
    # Channel resistance dominates over small metal patches
    assert result.r_total_ohm == pytest.approx(r_finger, rel=0.1)
    assert result.voltage_applied_V == 0.1
    assert result.current_A > 0
