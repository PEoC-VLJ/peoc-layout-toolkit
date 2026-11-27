"""SA-001: run ONE reproduction case and write its raw result as JSON.

Called by tools/sa001/reproduce.py in a separate process so that wall time and
peak memory belong to that case alone. Uses the baseline modules unchanged.

    python tools/sa001/run_case.py <case> <output_dir>
"""
from __future__ import annotations
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for folder in ("", "src", "klayout_power_switch_extractor"):
    p = str(ROOT / folder)
    if p not in sys.path:
        sys.path.insert(0, p)


def dev2_benchmarks(out: Path):
    from klayout_power_switch_extractor.resistance.validation_benchmarks import run_benchmarks
    return run_benchmarks()


def dev3_distributed(out: Path):
    from klayout_power_switch_extractor.resistance.distributed_benchmarks import run_cases
    result = run_cases()
    for case in result["cases"]:  # drop bulky field dumps; keep scalar results
        for row in case["fem"] + case["fvm"]:
            for key in ("nodes_um", "triangles", "potential_v", "positions_um"):
                row.pop(key, None)
    return result


def scaling(out: Path):
    """Full-width-contact rectangle: exact R = Rs*L/W. Measures solver scaling."""
    from klayout_power_switch_extractor.resistance.validation_benchmarks import (
        make_layout, rectangle, solve_record)
    layout = make_layout([("1/0", (0, 0, 10, 2))])
    electrical = {"layers": {"1/0": 1.0}}
    rows = []
    for h in (0.2, 0.1, 0.05, 0.025):
        t0 = time.perf_counter()
        try:
            row = solve_record(layout, electrical, rectangle("1/0", (0, 0, .2, 2), "S"),
                               rectangle("1/0", (9.8, 0, 10, 2), "D"), h)
            row["status"] = "OK"
        except Exception as exc:  # record the failure, do not hide it
            row = dict(mesh_target_um=h, status="FAILED", error=f"{type(exc).__name__}: {exc}")
        row["wall_s"] = time.perf_counter() - t0
        row["analytic_resistance_ohm"] = (9.8 - 0.2) / 2.0
        rows.append(row)
        if row["status"] != "OK":
            break
    return dict(classification="analytic_scaling_benchmark_constructed", rows=rows)


def multifinger(out: Path, mesh_um: float):
    import copy
    from klayout_power_switch_extractor.resistance.backend_config import load_backend_config
    from klayout_power_switch_extractor.resistance.multifinger_backend import MultifingerPspBackend
    from klayout_power_switch_extractor.resistance.multifinger_pilot import build_multifinger_pilot
    b = load_backend_config(ROOT / "validation/dev4/backend.json")
    backend = MultifingerPspBackend(b.pdk_root, executable=b.executable, osdi=b.osdi,
                                    expected_version=b.expected_version,
                                    osdi_build_manifest=b.osdi_build_manifest,
                                    runtime_artifacts=b.runtime_artifacts)
    base = json.loads((ROOT / "Examples/constructed_dev5/constructed_connected.json").read_text())
    base["gds"] = str(ROOT / "Examples/constructed_dev5" / base["gds"])
    base["technology_profile"] = str(ROOT / "klayout_power_switch_extractor/profiles/data/ihp_sg13g2_reference_v0204.json")
    config = copy.deepcopy(base)
    config["mesh_target_um"] = mesh_um
    y = -0.8  # bottom Source pad, as in docs/dev5_evidence/convergence/h*_bottom
    config["external_contacts"]["S"]["polygon_um"] = [[-1.5, y], [-1.25, y], [-1.25, y + .2], [-1.5, y + .2]]
    out.mkdir(parents=True, exist_ok=True)
    cfg = out / "config.json"
    cfg.write_text(json.dumps(config))
    klayout = str(Path.home() / "AppData/Roaming/KLayout/klayout_app.exe")
    t0 = time.perf_counter()
    request, ports, _ = build_multifinger_pilot(cfg, backend.pdk_root, klayout, out / "prep", backend)
    t_prep = time.perf_counter() - t0
    t1 = time.perf_counter()
    result = backend.solve_dc(request, out / "dc", external_ports=ports)
    t_solve = time.perf_counter() - t1
    keep = ("status", "terminal_current_a", "terminal_secant_resistance_ohm", "kcl_relative_error",
            "power_relative_error", "passive_power_w", "device_power_w", "network_sha256",
            "geometry_sha256", "profile_sha256", "simulator_exit_code")
    summary = {k: result.get(k) for k in keep}
    summary["fingers"] = [dict(device_id=f.get("device_id"), id_d_a=f.get("currents_a", {}).get("D"),
                               **{k: v for k, v in f.items() if k in ("vgs_v", "vds_v", "vbs_v", "effective_secant_ohm")})
                          for f in result.get("fingers", [])]
    summary["network_nodes"] = len(request.network.nodes)
    summary["network_edges"] = len(request.network.edges)
    summary["prepare_wall_s"] = t_prep
    summary["solve_wall_s"] = t_solve
    summary["mesh_target_um"] = mesh_um
    return summary


def psp_rs_ablation(out: Path):
    """Quantify PSP's internal S/D series resistance (RSW1) with the official card.

    Same deck twice: mos_tt as shipped (sg13g2_lv_nmos_rsw1 = 0.72) and with
    that multiplier set to 0. Devices: the 10 um finger used in 1.gds and the
    5 um S542 test device (measured in IHP-Open-PDK libs.doc/meas). Only the
    copy in the output folder is edited; third_party/ stays untouched.
    """
    import re
    import shutil
    import subprocess
    from klayout_power_switch_extractor.resistance.backend_config import load_backend_config
    b = load_backend_config(ROOT / "validation/dev4/backend.json")
    models = Path(b.pdk_root) / "ngspice" / "models"
    # Gate biases measured on S540_2 (0.912/1.131/1.35 V) and S542_1 (0.918/1.134/1.35 V),
    # plus 1.0 V, the gate bias of the archived 10-finger run.
    biases = [(vg, vd) for vg in (0.912, 0.918, 1.0, 1.131, 1.134, 1.35) for vd in (0.05, 0.1)]
    # name -> instance parameters; S540_2 / S542_1 geometry copied from their MDM headers.
    devices = {
        "finger_1gds": "w=10u l=0.13u ng=1 as=1.9p ad=1.9p ps=10.38u pd=10.38u",
        "S540_2": "w=10u l=0.13u ng=1 as=3.4p ad=3.4p ps=20.68u pd=20.68u",
        "S542_1": "w=5u l=0.13u ng=1 as=1.7p ad=1.7p ps=10.68u pd=10.68u",
    }
    names = list(devices)
    results = {}
    for variant, mult in (("tt_as_shipped", None), ("rsw1_zero", 0.0)):
        d = out / variant
        d.mkdir(parents=True, exist_ok=True)
        for f in models.glob("*.lib"):
            shutil.copy2(f, d / f.name)
        b.osdi.verify(); b.executable.verify()
        shutil.copy2(b.osdi.path, d / "psp103.osdi")
        corner = (d / "cornerMOSlv.lib").read_text()
        if mult is not None:
            corner, n = re.subn(r"(\.param sg13g2_lv_nmos_rsw1\s*=\s*)0\.7200", rf"\g<1>{mult:.4f}", corner, count=1)
            assert n == 1, "mos_tt rsw1 line not found"
            (d / "cornerMOSlv.lib").write_text(corner)
        lines = ['* SA-001 PSP RSW1 ablation', '.lib "cornerMOSlv.lib" mos_tt', '.temp 27',
                 'VG g 0 1', 'VB b 0 0']
        for k, name in enumerate(names, 1):
            lines += [f'VD{k} d{k} 0 0.05', f'X{k} d{k} g 0 b sg13_lv_nmos {devices[name]}']
        lines += ['.control', 'pre_osdi psp103.osdi']
        for vg, vd in biases:
            lines += [f'alter VG dc {vg}'] + [f'alter VD{k} dc {vd}' for k in range(1, len(names) + 1)] + ['op']
            lines += [f'echo "ROW {vg} {vd} ' + " ".join(f"$&i(VD{k})" for k in range(1, len(names) + 1)) + '"']
        lines += ['quit', '.endc', '.end']
        (d / "ablation.cir").write_text("\n".join(lines) + "\n")
        run = subprocess.run([str(b.executable.path), "-b", "ablation.cir"], cwd=d, capture_output=True, text=True, timeout=600)
        (d / "stdout.log").write_text(run.stdout)
        (d / "stderr.log").write_text(run.stderr)
        rows = []
        for line in run.stdout.splitlines():
            if line.startswith("ROW "):
                parts = line.split()
                vg, vd = float(parts[1]), float(parts[2])
                for name, raw in zip(names, parts[3:]):
                    i = -float(raw)  # ngspice reports current into the + node of VD: negative
                    rows.append(dict(device=name, vgs_v=vg, vds_v=vd, id_a=i, rsec_ohm=vd / i))
        results[variant] = dict(exit_code=run.returncode, rows=rows)
    measured = {}
    import zipfile
    sys.path.insert(0, str(ROOT / "Testing/PEoC_IHP_S542_RON_Benchmark"))
    import mdm_ron
    z = zipfile.ZipFile(ROOT / "IHP-Open-PDK-main/IHP-Open-PDK-main.zip")
    for name, key in (("S540_2", "SG13_nmos~W10u0_L0u13_S540_2~dc_idvd~300K.mdm"),
                      ("S542_1", "SG13_nmos~W05u0_L0u13_S542_1~dc_idvd~300K.mdm")):
        member = "IHP-Open-PDK-main/ihp-sg13g2/libs.doc/meas/MOS/SG13_nmosXm1Y3/" + key
        path = out / key
        path.write_bytes(z.read(member))
        _, recs = mdm_ron.read_mdm(path)
        measured[name] = dict(source=member, pdk_zip_comment=z.comment.decode(),
                              rows=[r for r in recs if r["vds_V"] in (0.05, 0.1)])
    return dict(classification="same_model_parameter_ablation_plus_measured_single_devices",
                rsw1_ohm_at_1um=dict(card=130.0, tt_multiplier=0.72, effective=130.0 * 0.72),
                devices=devices, results=results, measured=measured)


CASES = {
    "psp_rs_ablation": psp_rs_ablation,
    "dev2_benchmarks": dev2_benchmarks,
    "dev3_distributed": dev3_distributed,
    "scaling": scaling,
    "multifinger_0.3": lambda out: multifinger(out, 0.3),
    "multifinger_0.2": lambda out: multifinger(out, 0.2),
    "multifinger_0.1": lambda out: multifinger(out, 0.1),
}

if __name__ == "__main__":
    case, out = sys.argv[1], Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    result = CASES[case](out)
    result["_case_wall_s"] = time.perf_counter() - t0
    (out / "result.json").write_text(json.dumps(result, indent=1, default=str), encoding="utf8")
