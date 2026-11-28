"""Coupled PSP / distributed-interconnect DC solution (SA-003).

Pieces
  * PassiveReduction: exact Schur complement of the assembled passive operator K
    onto the retained port nodes (external D/S + every finger access node). The
    reduced operator is checked (symmetry, zero row sums, PSD) and the interior field
    is recoverable: v_I = -X v_R with X = K_II^-1 K_IR.
  * multiport_netlist: writes the reduced operator to SPICE without changing any
    coefficient: an off-diagonal K_ij = -g becomes a resistor 1/g when g > 0 and a
    linear VCCS (G element, gm = g, controlled by its own terminals) when g < 0.
    Nothing is clipped; the netlist is parsed back and compared with K_red.
  * PspRuntime: the hash-pinned ngspice-47 + PSP103 OSDI of validation/dev4.
  * solve_operating_point: one DC operating point. ngspice solves the complete
    nonlinear circuit (Newton with its own gmin/source stepping); every finger is a
    separate, unmodified sg13_lv_nmos instance at its own local nodes. Afterwards the
    solution is verified independently: KCL at every port with the actual PSP
    terminal currents, KCL of the recovered field against the ORIGINAL matrix,
    terminal-current conservation and the power balance.

Sign convention: every terminal current is positive INTO the element it is reported
for (external currents: into the extracted network; device currents: into the PSP
terminal). Power P = sum V*I is then absorbed power.
"""
from __future__ import annotations
from dataclasses import dataclass, field
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np
import scipy.sparse as sp
import scipy.sparse.csgraph as csgraph

from .sparse_fem import factorize_spd

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BACKEND = ROOT / 'validation/dev4/backend.json'
SPICE_OPTIONS = dict(reltol=1e-9, abstol=1e-15, vntol=1e-12)   # recorded with every result
TERMINALS = ('D', 'G', 'S', 'B')


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


# --------------------------------------------------------------------------- reduction
@dataclass
class PassiveReduction:
    ports: list                 # retained port names, order of K_red
    port_index: dict            # port name -> row in the full matrix
    k_red: np.ndarray           # dense reduced operator (S)
    x: np.ndarray | None        # K_II^-1 K_IR (n_I x n_R) for field recovery
    interior: np.ndarray        # interior node rows (full matrix)
    excluded: np.ndarray        # rows of floating components (no port): no current
    matrix: object              # full CSR operator
    checks: dict = field(default_factory=dict)
    timings_s: dict = field(default_factory=dict)
    k_red_raw: np.ndarray | None = None   # symmetrised Schur complement BEFORE the diagonal policy (SA-004 record)

    def recover(self, v_ports):
        """Full potential vector (NaN on excluded floating nodes)."""
        v = np.full(self.matrix.shape[0], np.nan)
        r = np.array([self.port_index[p] for p in self.ports])
        v[r] = v_ports
        if len(self.interior):
            v[self.interior] = -self.x @ v_ports
        return v


REDUCTION_BUDGET = dict(
    diagonal_correction_vs_cancellation_scale=1e-10,   # per row: |dK_ii| / (|K_RR,ii| + sum_j |K_RI,ij X_ji|)
    diagonal_correction_vs_operator_scale=1e-6,        # global:  max |dK_ii| / max |K_red,ii|
    asymmetry_vs_operator_scale=1e-9,
    port_current_vs_unreduced=1e-9,                    # max |I_red - I_full| / max |I_full|, independent factorisation
    energy_vs_unreduced=1e-9)                          # |v^T K_red v - v_full^T K v_full| / v_full^T K v_full


def reduce_passive(matrix, port_rows: dict, *, residual_tol=1e-10, verify=True, n_random=6, seed=0):
    """Schur complement of a passive operator onto the port rows.

    matrix: assembled FEM + via operator (symmetric, constants in its null space). Its
    off-diagonals are NOT assumed non-positive: obtuse P1 triangles give positive couplings,
    which are kept (counted, never clipped). port_rows: name -> row index; two names may not
    share one row (that is an ideal short, refused upstream). Components without any port
    carry no current and are excluded (reported).

    Diagonal policy (SA-003, audited in SA-004): the computed diagonal of K_RR - K_RI X suffers
    cancellation; it is replaced by -(sum of off-diagonals) (exact gauge invariance) and the
    change is recorded and bounded per row by REDUCTION_BUDGET relative to the magnitude of the
    cancelling terms. The reduction is then verified against an UNREDUCED solve with an
    independent factorisation (COLAMD + partial pivoting) for representative port vectors:
    port currents and energy must agree within REDUCTION_BUDGET or the reduction is refused."""
    t = {}
    t0 = time.perf_counter()
    n = matrix.shape[0]
    rows = list(port_rows.values())
    if len(set(rows)) != len(rows):
        raise ValueError('Two ports share one ideal node (short)')
    pattern = matrix.copy(); pattern.data = np.abs(pattern.data); pattern.eliminate_zeros()
    ncomp, labels = csgraph.connected_components(pattern, directed=False)
    port_comps = {int(labels[r]) for r in rows}
    active = np.isin(labels, list(port_comps))
    is_port = np.zeros(n, bool); is_port[rows] = True
    interior = np.where(active & ~is_port)[0]
    excluded = np.where(~active)[0]
    r = np.array(rows)
    k_rr = matrix[r][:, r].toarray()
    t['partition_s'] = time.perf_counter() - t0
    offm = (matrix - sp.diags(matrix.diagonal())).tocsr(); offm.eliminate_zeros()
    checks = dict(full_nodes=int(n), retained_ports=len(rows), interior_nodes=int(len(interior)),
                  excluded_floating_nodes=int(len(excluded)), excluded_floating_components=int(ncomp - len(port_comps)),
                  port_components=len(port_comps),
                  original_positive_off_diagonals=int((offm.data > 0).sum() // 2),
                  original_off_diagonals=int(offm.nnz // 2),
                  original_operator_note='positive off-diagonal couplings (obtuse triangles) are kept: the FEM operator is not '
                                         'assumed to be an M-matrix')
    x = None
    canc = np.abs(np.diag(k_rr)).astype(float)
    if len(interior):
        t0 = time.perf_counter()
        k_ii = matrix[interior][:, interior].tocsc()
        k_ir = matrix[interior][:, r].toarray()
        solve, info = factorize_spd(k_ii, rhs_check=k_ir[:, 0] if k_ir.shape[1] else None)
        x = solve(k_ir)
        x = x.reshape(len(interior), len(rows))
        res = float(np.linalg.norm(k_ii @ x - k_ir) / (np.linalg.norm(k_ir) or 1.0))
        if not res < residual_tol:
            raise ArithmeticError(f'Schur complement solve residual {res:.3e} above {residual_tol}')
        k_ri = matrix[r][:, interior]
        k_red = k_rr - k_ri @ x
        canc = canc + np.asarray(abs(k_ri).multiply(np.abs(x.T)).sum(axis=1)).ravel()
        checks.update(interior_factorisation=info['ordering'], interior_factor_nnz=int(info['factor_nnz']),
                      interior_fallback=info['fallback'], schur_solve_relative_residual=res)
        t['schur_s'] = time.perf_counter() - t0
    else:
        k_red = k_rr
    k_red = np.asarray(k_red)
    scale = float(np.max(np.abs(np.diag(k_red)))) or 1.0
    asym = float(np.max(np.abs(k_red - k_red.T))) / scale
    k_red = 0.5 * (k_red + k_red.T)
    k_raw = k_red.copy()
    rowsum = float(np.max(np.abs(k_red.sum(axis=1)))) / scale
    offd = k_red - np.diag(np.diag(k_red))
    new_diag = -offd.sum(axis=1)
    delta = np.abs(new_diag - np.diag(k_red))
    correction = float(np.max(delta)) / scale
    per_row = float(np.max(delta / np.where(canc > 0, canc, 1.0)))
    k_red = offd + np.diag(new_diag)
    eig = np.linalg.eigvalsh(k_red)
    tol = 1e3 * np.finfo(float).eps * len(rows) * scale
    nzero = int(np.sum(np.abs(eig) <= tol))
    b = REDUCTION_BUDGET
    checks.update(asymmetry_relative=asym, max_row_sum_relative=rowsum,
                  diagonal_roundoff_correction_relative=correction,
                  diagonal_correction_vs_cancellation_scale_max=per_row,
                  diagonal_correction_frobenius_relative=float(np.linalg.norm(k_red - k_raw) / (np.linalg.norm(k_raw) or 1.0)),
                  diagonal_policy='diagonal = -(sum of off-diagonals), recorded; bounded per row by the cancellation scale',
                  error_budget=dict(b), gauge_invariance_max_abs_row_sum_after=float(np.max(np.abs(k_red.sum(axis=1)))) / scale,
                  smallest_eigenvalue=float(eig[0]), eigenvalue_tolerance=tol, zero_modes=nzero, symmetrised=True,
                  negative_off_diagonals=int(np.sum(offd > 0)), operator_scale_s=scale, passive=bool(eig[0] >= -tol),
                  expected_zero_modes=len(port_comps))
    if (asym > b['asymmetry_vs_operator_scale'] or correction > b['diagonal_correction_vs_operator_scale']
            or per_row > b['diagonal_correction_vs_cancellation_scale'] or eig[0] < -tol):
        raise ArithmeticError(f'Reduced passive operator failed checks: asym {asym:.2e}, diagonal correction {correction:.2e} '
                              f'(per-row vs cancellation scale {per_row:.2e}), min eig {eig[0]:.2e}')
    red = PassiveReduction(list(port_rows), dict(port_rows), k_red, x, interior, excluded, matrix, checks, t, k_raw)
    if verify:
        t0 = time.perf_counter()
        red.checks['unreduced_verification'] = verify_reduction(red, n_random=n_random, seed=seed)
        t['verification_s'] = time.perf_counter() - t0
        v = red.checks['unreduced_verification']
        if v['max_port_current_relative'] > b['port_current_vs_unreduced'] or v['max_energy_relative'] > b['energy_vs_unreduced']:
            raise ArithmeticError(f"Reduction exceeds the error budget against the unreduced system: port current "
                                  f"{v['max_port_current_relative']:.2e}, energy {v['max_energy_relative']:.2e}")
    return red


def _pairwise_energy(up, v):
    """v^T K v = sum_{i<j} -K_ij (v_i - v_j)^2 for symmetric K with zero row sums."""
    return float(np.sum(-up.data * (v[up.row] - v[up.col]) ** 2))


def verify_reduction(red, *, n_random=6, seed=0, vectors=None):
    """Port response and energy of K_red vs the UNREDUCED operator, interior solved with an
    independent factorisation (SuperLU COLAMD + partial pivoting, not the SPD path)."""
    import scipy.sparse.linalg as spla
    m = red.matrix
    r = np.array([red.port_index[p] for p in red.ports])
    nr = len(r)
    rng = np.random.default_rng(seed)
    vecs = list(vectors or [])
    if not vecs:
        if nr >= 2:
            e = np.zeros(nr); e[0], e[1] = 1.0, -1.0; vecs.append(e)
        for k in range(min(nr, 3)):
            e = np.zeros(nr); e[k] = 1.0; vecs.append(e)
        vecs += [rng.standard_normal(nr) for _ in range(n_random)]
        vecs.append(np.ones(nr))          # gauge mode: zero current expected
    active = np.zeros(m.shape[0], bool); active[r] = True
    if len(red.interior):
        active[red.interior] = True
        lu = spla.splu(m[red.interior][:, red.interior].tocsc(), permc_spec='COLAMD')
        k_ir = m[red.interior][:, r]
    up_full = sp.triu(m, k=1).tocoo(); up_red = sp.triu(sp.csr_matrix(red.k_red), k=1).tocoo()
    out = []
    for vp in vecs:
        v = np.zeros(m.shape[0]); v[r] = vp
        if len(red.interior):
            v[red.interior] = lu.solve(-(k_ir @ vp))
        i_full = (m @ v)[r]
        i_red = red.k_red @ vp
        e_full = _pairwise_energy(up_full, v); e_red = _pairwise_energy(up_red, vp)   # gauge-invariant, no level cancellation
        iscale = max(float(np.max(np.abs(i_full))), red.checks['operator_scale_s'] * float(np.max(np.abs(vp))))
        gauge = bool(np.allclose(vp, vp[0]))
        out.append(dict(port_current_relative=float(np.max(np.abs(i_red - i_full))) / iscale,
                        energy_relative=(abs(e_red - e_full) / abs(e_full)) if not gauge else
                        abs(e_red - e_full) / (red.checks['operator_scale_s'] * float(vp @ vp)),
                        gauge_vector=gauge, max_abs_full_current_a_per_v=float(np.max(np.abs(i_full)))))
    nongauge = [o for o in out if not o['gauge_vector']]
    gauge = [o for o in out if o['gauge_vector']]
    return dict(method='independent SuperLU COLAMD/partial-pivot solve of the interior; currents from the ORIGINAL matrix',
                normalisation='current error / max(max|I_full|, operator scale x max|v|); gauge-vector error / (operator scale x |v|); '
                              'energies in the pairwise form sum_{i<j} -K_ij (v_i - v_j)^2 of each operator',
                vectors=len(out), max_port_current_relative=max(o['port_current_relative'] for o in nongauge) if nongauge else 0.0,
                max_energy_relative=max(o['energy_relative'] for o in nongauge) if nongauge else 0.0,
                gauge_mode_max_current_relative=max((o['port_current_relative'] for o in gauge), default=None),
                rows=out)


# --------------------------------------------------------------------------- netlist
def multiport_netlist(k_red, node_names, prefix='PEX'):
    """Exact SPICE representation of a reduced Laplacian. Returns (lines, record)."""
    lines, nres, nvccs = [], 0, 0
    n = len(node_names)
    for i in range(n):
        for j in range(i + 1, n):
            g = -float(k_red[i, j])
            if g == 0.0:
                continue
            a, b = node_names[i], node_names[j]
            if g > 0:
                lines.append(f'R{prefix}{i}_{j} {a} {b} {1.0 / g:.17g}'); nres += 1
            else:
                # Signed algebraic coupling: I(a->b) = g (V_a - V_b) with g < 0. A reciprocal
                # linear element of the passive multiport, not a material resistor.
                lines.append(f'G{prefix}{i}_{j} {a} {b} {a} {b} {g:.17g}'); nvccs += 1
    return lines, dict(resistors=nres, signed_vccs=nvccs,
                       representation='pairwise exact: K_ij = -g -> R = 1/g (g > 0) or VCCS gm = g (g < 0); no clipping')


def parse_multiport(lines, node_names, prefix='PEX'):
    """Rebuild the Laplacian from the emitted elements (equivalence check)."""
    idx = {nm: i for i, nm in enumerate(node_names)}
    k = np.zeros((len(node_names), len(node_names)))
    for line in lines:
        f = line.split()
        if f[0].startswith('R' + prefix):
            g = 1.0 / float(f[3]); a, b = idx[f[1]], idx[f[2]]
        elif f[0].startswith('G' + prefix):
            if f[1:3] != f[3:5]:
                raise ValueError('VCCS must be self-controlled')
            g = float(f[5]); a, b = idx[f[1]], idx[f[2]]
        else:
            continue
        k[a, a] += g; k[b, b] += g; k[a, b] -= g; k[b, a] -= g
    return k


# --------------------------------------------------------------------------- devices
@dataclass
class FingerDevice:
    """One compact-model instance (or a test conductance) at its own local nodes.

    pins: PSP pin ('D','G','S','B') -> circuit node name (LVS orientation).
    drain_side_pin: which of the PSP pins 'D'/'S' is electrically on the external-drain
    side (LVS labels are not geometric roles; NMOS is symmetric)."""
    device_id: str
    pins: dict
    drain_side_pin: str = 'D'
    kind: str = 'psp'                      # 'psp' | 'conductance' (Test D only)
    model: str = 'sg13_lv_nmos'
    w_um: float | None = None
    l_um: float | None = None
    ng: int = 1
    m: float = 1
    geometry: dict | None = None           # AS/AD in um^2, PS/PD in um (LVS); None -> wrapper defaults
    conductance_s: float | None = None
    position_um: tuple | None = None

    def spice(self, k):
        if self.kind == 'conductance':
            return [f'Vsense_{k}_D {self.pins["D"]} f{k}_D 0', f'Vsense_{k}_S {self.pins["S"]} f{k}_S 0',
                    f'RDEV{k} f{k}_D f{k}_S {1.0 / self.conductance_s:.17g}']
        out = [f'Vsense_{k}_{t} {self.pins[t]} f{k}_{t} 0' for t in TERMINALS]
        line = (f'XM{k} f{k}_D f{k}_G f{k}_S f{k}_B {self.model} w={self.w_um:.12g}u l={self.l_um:.12g}u '
                f'ng={self.ng} m={self.m:.17g}')
        if self.geometry:
            g = self.geometry
            line += (f' as={g["AS"] * 1e-12:.17g} ad={g["AD"] * 1e-12:.17g}'
                     f' ps={g["PS"] * 1e-6:.17g} pd={g["PD"] * 1e-6:.17g}')
        out.append(line)
        return out

    def pin_names(self):
        return ('D', 'S') if self.kind == 'conductance' else TERMINALS


# --------------------------------------------------------------------------- runtime
class BackendUnavailable(RuntimeError):
    pass


class PspRuntime:
    """Hash-pinned ngspice + PSP103 OSDI + official model cards (no substitute model)."""

    def __init__(self, config=DEFAULT_BACKEND):
        from .backend_config import load_backend_config
        self.config_path = Path(config)
        if not self.config_path.is_file():
            raise BackendUnavailable(f'Backend configuration not found: {config}')
        b = load_backend_config(self.config_path)
        self.pdk_root = b.pdk_root
        self.executable, self.osdi, self.manifest = b.executable, b.osdi, b.osdi_build_manifest
        self.version = b.expected_version
        self.runtime_artifacts = b.runtime_artifacts
        self._verified = None

    def verify(self):
        if self._verified:
            return self._verified
        from ..geometry.ihp_lvs import verify_pdk
        for a in (self.executable, self.osdi, self.manifest, *self.runtime_artifacts):
            if not Path(a.path).is_file():
                raise BackendUnavailable(f'Missing pinned artifact {a.path}')
            a.verify()
        meta = verify_pdk(self.pdk_root)
        build = json.loads(Path(self.manifest.path).read_text(encoding='utf8'))
        if build.get('osdi_sha256') != self.osdi.sha256 or build.get('pdk_commit') != meta['commit']:
            raise BackendUnavailable('OSDI build provenance does not match the pinned binary/PDK')
        if build['source_sha256'] != sha256(self.pdk_root / build.get('source_entry', 'verilog-a/psp103/psp103.va')):
            raise BackendUnavailable('PSP Verilog-A source hash mismatch')
        ver = subprocess.run([self.executable.path, '--version'], capture_output=True, text=True, timeout=30)
        if self.version not in ver.stdout + ver.stderr:
            raise BackendUnavailable('ngspice version mismatch')
        corners = set(re.findall(r'^\.lib\s+(mos_\w+)', (self.pdk_root / 'ngspice/models/cornerMOSlv.lib').read_text(), re.M | re.I))
        self._verified = dict(ngspice=self.version, ngspice_sha256=self.executable.sha256, osdi_sha256=self.osdi.sha256,
                              osdi_build=dict(compiler=build.get('compiler_version'), source=build.get('source_entry'),
                                              source_sha256=build.get('source_sha256')),
                              pdk_commit=meta['commit'], model_validity_um=meta['model_validity_um'],
                              model_card_version=meta.get('model_card_declared_version'),
                              corners=sorted(c.lower() for c in corners),
                              model_lib_sha256={p.name: sha256(p) for p in sorted((self.pdk_root / 'ngspice/models').glob('*.lib'))})
        return self._verified

    def run(self, circuit_lines, workdir, *, prints=(), timeout=300, show_opvars=None):
        """Run one DC operating point. Returns dict(raw, printed, diagnostics, ...).
        show_opvars (SA-005): list of PSP operating-point variables read for ALL PSP instances with one
        ngspice `show` table instead of one `print` per value (per-value prints cost O(circuit) each:
        11200 prints took ~200 s on NG200). `show` prints 6 significant digits; these opvars are only used
        for the on-state / saturation classification, never for currents (raw file, full precision)."""
        from .ngspice_backend import read_ascii_operating_point
        from .ngspice_diagnostics import classify_ngspice_output
        self.verify()
        out = Path(workdir); out.mkdir(parents=True, exist_ok=True)
        for p in (self.pdk_root / 'ngspice/models').glob('*.lib'):
            shutil.copyfile(p, out / p.name)
        shutil.copyfile(self.osdi.path, out / 'psp103.osdi')
        (out / 'circuit.cir').write_text('\n'.join(circuit_lines) + '\n.end\n', encoding='ascii')
        ctl = ['* driver', '.control', 'pre_osdi psp103.osdi', 'source circuit.cir', 'op', 'set numdgt=15']
        ctl += [f'print {p}' for p in prints]
        if show_opvars:
            ctl += ['set width=10000000', 'show n : ' + ' '.join(show_opvars) + ' > opvars_show.txt']
        ctl += ['set filetype=ascii', 'write operating_point.raw all', 'quit', '.endc', '.end']
        (out / 'driver.cir').write_text('\n'.join(ctl) + '\n', encoding='ascii')
        (out / 'spinit').write_text('')
        env = dict(os.environ, SPICE_USERINIT_DIR=str(out), SPICE_SCRIPTS=str(out))
        startup = None
        if os.name == 'nt':
            startup = subprocess.STARTUPINFO(); startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW; startup.wShowWindow = 0
        t0 = time.perf_counter()
        try:
            run = subprocess.run([self.executable.path, '-n', '-b', 'driver.cir'], cwd=out, env=env, capture_output=True,
                                 timeout=timeout, startupinfo=startup)
        except subprocess.TimeoutExpired:
            return dict(status='NOT_CONVERGED', returncode=None, wall_s=time.perf_counter() - t0, diagnostics=dict(error='timeout'),
                        workdir=str(out), circuit_sha256=sha256(out / 'circuit.cir'), raw=None, printed={},
                        log_tail=f'ngspice did not finish within {timeout} s')
        wall = time.perf_counter() - t0
        stdout, stderr = run.stdout.decode('utf8', 'replace'), run.stderr.decode('utf8', 'replace')
        (out / 'ngspice_stdout.log').write_text(stdout, encoding='utf8'); (out / 'ngspice_stderr.log').write_text(stderr, encoding='utf8')
        try:
            diagnostics = classify_ngspice_output(stdout, stderr)
            solver_error = None
        except RuntimeError as exc:   # explicit ngspice error line: never a solution
            diagnostics, solver_error = dict(error=str(exc)), str(exc)
        raw_path = out / 'operating_point.raw'
        failed = (run.returncode != 0 or not raw_path.is_file() or solver_error is not None
                  or re.search(r'(?i)no convergence|singular matrix|timestep too small|simulation\(s\) aborted|'
                               r'gmin stepping failed.*\n.*source stepping failed', stdout + stderr))
        result = dict(returncode=run.returncode, wall_s=wall, diagnostics=diagnostics, workdir=str(out),
                      circuit_sha256=sha256(out / 'circuit.cir'))
        if failed or not raw_path.is_file():
            result.update(status='NOT_CONVERGED', raw=None, printed={}, log_tail=(stdout + stderr)[-3000:])
            return result
        raw = read_ascii_operating_point(raw_path)
        printed = {}
        for m in re.finditer(r'^(@\S+)\s*=\s*([-+0-9.eE]+)\s*$', stdout, re.M):
            printed[m.group(1).lower()] = float(m.group(2))
        if show_opvars and (out / 'opvars_show.txt').is_file():
            printed.update(parse_show_opvars((out / 'opvars_show.txt').read_text(errors='replace'), show_opvars))
        result.update(status='SOLVED', raw=raw, printed=printed)
        return result


def parse_show_opvars(text, names, model='sg13_lv_nmos'):
    """Parse an ngspice `show n : <vars>` table into {'@n.xm<k>.n<model>[var]': value}.
    Device names are truncated by ngspice; the instance index k is read from 'n.xm<k>'."""
    out = {}
    cols = None
    for line in text.splitlines():
        f = line.split()
        if not f:
            continue
        if f[0] == 'device':
            cols = []
            for d in f[1:]:
                m = re.match(r'n\.xm(\d+)\.', d)
                cols.append(int(m.group(1)) if m else None)
        elif cols is not None and f[0] in names:
            for k, v in zip(cols, f[1:]):
                if k is not None:
                    try:
                        out[f'@n.xm{k}.n{model}[{f[0]}]'] = float(v)
                    except ValueError:
                        pass
    return out


SHOW_OPVARS_THRESHOLD = 200   # PSP instances above which opvars come from one `show` table (6 digits)


# --------------------------------------------------------------------------- problem
@dataclass
class CoupledProblem:
    """reduction: PassiveReduction or None (fingers wired straight to external nodes).
    external: name ('D','S','G','B') -> circuit node name. Port names of the reduction
    are used as circuit node names directly."""
    reduction: PassiveReduction | None
    fingers: list
    external: dict
    layer_of_block: list | None = None     # per element block: layer (for power partition)
    system: object = None                  # SparseSystem (element blocks, lumped vias) of the full field
    system_index: object = None            # full-matrix row of each SparseSystem node
    meta: dict = field(default_factory=dict)


def build_circuit(problem: CoupledProblem, bias: dict, *, corner, temperature_c, options=None, title='PEoC SA-003',
                  current_drive=None):
    """bias: external terminal -> voltage (V). current_drive (SA-005): terminal -> current (A) INTO the
    network; that terminal is driven by an ideal current source (with a 0 V sense source), its
    voltage is solved by ngspice's Newton iteration (exact fixed-current operating point)."""
    opts = dict(SPICE_OPTIONS, **(options or {}))
    lines = [f'* {title}: official PSP + reduced BEOL multiport (no substitute model)',
             f'.lib "cornerMOSlv.lib" {corner}', f'.temp {temperature_c:.12g}',
             '.options ' + ' '.join(f'{k}={v}' for k, v in opts.items())]
    record = {}
    if problem.reduction is not None and sp.issparse(problem.reduction.k_red):
        from .sparse_reduction import sparse_multiport_netlist, parse_sparse_multiport
        t0 = time.perf_counter()
        ml, record = sparse_multiport_netlist(problem.reduction.k_red, problem.reduction.ports)
        lines += ml
        k_back = parse_sparse_multiport(ml, problem.reduction.ports)
        scale = float(abs(problem.reduction.k_red).max()) or 1.0
        record['netlist_vs_matrix_max_relative'] = float(abs(k_back - problem.reduction.k_red).max()) / scale
        record['netlist_s'] = time.perf_counter() - t0
    elif problem.reduction is not None:
        t0 = time.perf_counter()
        ml, record = multiport_netlist(problem.reduction.k_red, problem.reduction.ports)
        lines += ml
        k_back = parse_multiport(ml, problem.reduction.ports)
        scale = float(np.max(np.abs(problem.reduction.k_red))) or 1.0
        record['netlist_vs_matrix_max_relative'] = float(np.max(np.abs(k_back - problem.reduction.k_red))) / scale
        record['netlist_s'] = time.perf_counter() - t0
    current_drive = dict(current_drive or {})
    for t, node in problem.external.items():
        if t in current_drive:
            # into the network at `node`: I flows 0 -> x_t (source) -> node (sense, + at node, so i(vext) = -I)
            lines.append(f'VEXT_{t} {node} xdrv_{t} 0')
            lines.append(f'IEXT_{t} 0 xdrv_{t} dc {float(current_drive[t]):.17g}')
        else:
            lines.append(f'VEXT_{t} {node} 0 {float(bias[t]):.17g}')
    for k, f in enumerate(problem.fingers):
        lines += f.spice(k)
    return lines, record, opts


def solve_operating_point(problem: CoupledProblem, bias: dict, runtime: PspRuntime, workdir, *, corner='mos_tt',
                          temperature_c=27.0, options=None, current_floor_a=1e-9, vgt_min_v=0.2,
                          rel_tol=1e-6, abs_current_floor_a=1e-12, abs_power_floor_w=1e-15, timeout_s=300, current_drive=None):
    """Solve and verify one DC point. Returns a result dict (status codes, no exceptions
    for physical conditions). current_drive: {terminal: A into the network} (fixed-current mode)."""
    t_start = time.perf_counter()
    lines, netrec, opts = build_circuit(problem, bias, corner=corner, temperature_c=temperature_c, options=options,
                                        current_drive=current_drive)
    prints = []
    n_psp = sum(1 for f in problem.fingers if f.kind == 'psp')
    use_show = n_psp > SHOW_OPVARS_THRESHOLD
    if not use_show:
        for k, f in enumerate(problem.fingers):
            if f.kind == 'psp':
                prints += [f'@n.xm{k}.n{f.model}[{v}]' for v in ('vth', 'vgt', 'vdss', 'ids')]
    t_net = time.perf_counter() - t_start
    run = runtime.run(lines, workdir, prints=prints, timeout=timeout_s,
                      show_opvars=('vth', 'vgt', 'vdss', 'ids') if use_show else None)
    res = dict(schema='peoc.mos_operating_point/1', bias_external_v=dict(bias), current_drive_a=dict(current_drive or {}),
               corner=corner, temperature_c=temperature_c,
               spice_options=opts, netlist=netrec, simulator=dict(status=run['status'], returncode=run['returncode'],
               wall_s=run['wall_s'], diagnostics=run['diagnostics'], workdir=run['workdir'], circuit_sha256=run['circuit_sha256'],
               newton='ngspice DC operating point: Newton-Raphson with its default gmin and source stepping fallbacks',
               opvar_source='ngspice show table (6 significant digits)' if use_show else 'ngspice print (15 digits)'))
    if run['status'] != 'SOLVED':
        res.update(status='NOT_CONVERGED', R_DS_on_ohm=None,
                   diagnostics=['ngspice did not reach a DC operating point; no resistance reported.'],
                   log_tail=run.get('log_tail'))
        return res
    out = _postprocess(problem, res, run['raw'], run['printed'], t_start=t_start, timings=dict(netlist_generation=t_net, ngspice_wall=run['wall_s']),
                       current_floor_a=current_floor_a, vgt_min_v=vgt_min_v, rel_tol=rel_tol, abs_current_floor_a=abs_current_floor_a,
                       abs_power_floor_w=abs_power_floor_w)
    out['circuit_size'] = dict(lines=len(lines), passive_elements=netrec.get('resistors', 0) + netrec.get('signed_vccs', 0),
                               device_instances=len(problem.fingers),
                               retained_nodes=len(problem.reduction.ports) if problem.reduction is not None else 0)
    return out


def _postprocess(problem, res, raw, printed, *, t_start, timings=None, current_floor_a=1e-9, vgt_min_v=0.2, rel_tol=1e-6,
                abs_current_floor_a=1e-12, abs_power_floor_w=1e-15):
    """Shared verification and reporting of one solved DC point (SA-005 split of solve_operating_point).
    raw: {'v(<node>)': V, 'i(vext_<t>)': A, 'i(vsense_<k>_<t>)': A} with the ngspice sign conventions;
    printed: PSP opvars {'@n.xm<k>.n<model>[<var>]': value}."""
    run = dict(printed=printed)
    V = lambda node: 0.0 if node == '0' else raw[f'v({node.lower()})']
    # external terminal currents INTO the network (source branch current is + -> - inside the source)
    ext_i = {t: -raw[f'i(vext_{t.lower()})'] for t in problem.external}
    ext_v = {t: V(node) for t, node in problem.external.items()}
    fingers = []
    port_inj = {}
    p_dev_total = 0.0
    for k, f in enumerate(problem.fingers):
        cur = {t: raw[f'i(vsense_{k}_{t.lower()})'] for t in f.pin_names()}   # into the device pin
        vol = {t: V(f.pins[t]) for t in f.pin_names()}
        for t in f.pin_names():
            port_inj[f.pins[t]] = port_inj.get(f.pins[t], 0.0) + cur[t]
        p_dev = sum(vol[t] * cur[t] for t in cur)
        p_dev_total += p_dev
        dp = f.drain_side_pin; sp_ = 'S' if dp == 'D' else 'D'
        row = dict(device_id=f.device_id, model=f.model if f.kind == 'psp' else 'test_conductance', kind=f.kind,
                   w_um=f.w_um, l_um=f.l_um, position_um=f.position_um, pins=dict(f.pins), drain_side_pin=dp,
                   currents_into_pins_a=cur, pin_voltages_v=vol, power_w=p_dev,
                   id_a=cur[dp], vds_v=vol[dp] - vol[sp_], current_closure_a=sum(cur.values()))
        if f.kind == 'psp':
            row.update(vgs_v=vol['G'] - vol[sp_], vbs_v=vol['B'] - vol[sp_], ig_a=cur['G'], ib_a=cur['B'])
            pv = {v: run['printed'].get(f'@n.xm{k}.n{f.model}[{v}]') for v in ('vth', 'vgt', 'vdss', 'ids')}
            row['psp_opvars'] = pv
        fingers.append(row)
    # --- KCL at every circuit node of the passive part, with the actual device currents
    kcl = {}
    nodes = set(port_inj) | set(problem.external.values())
    into_network = {}
    v_full = None
    if problem.reduction is not None:
        red = problem.reduction
        nodes |= set(red.ports)
        v_ports = np.array([V(p) for p in red.ports])
        flow = red.port_flow(v_ports) if hasattr(red, 'port_flow') else red.k_red @ v_ports   # current leaving each port
        into_network = {p: float(flow[i]) for i, p in enumerate(red.ports)}
        v_full = red.recover(v_ports)
        full_res = red.matrix @ np.nan_to_num(v_full)
        interior_kcl = float(np.max(np.abs(full_res[red.interior]))) if len(red.interior) else 0.0
        r = np.array([red.port_index[p] for p in red.ports])
        kcl.update(recovered_interior_kcl_max_abs_a=interior_kcl,
                   reduced_vs_original_port_current_max_abs_a=float(np.max(np.abs(full_res[r] - flow))))
    else:
        kcl.update(recovered_interior_kcl_max_abs_a=0.0, reduced_vs_original_port_current_max_abs_a=0.0)
    resid = {}
    for node in nodes:
        ext_in = sum(ext_i[t] for t, n in problem.external.items() if n == node)
        resid[node] = ext_in - into_network.get(node, 0.0) - port_inj.get(node, 0.0)
    kcl['node_kcl_max_abs_a'] = float(max(abs(x) for x in resid.values())) if resid else 0.0
    kcl['nodes_checked'] = len(resid)
    i_scale = max([abs(x) for x in ext_i.values()] + [abs(f['id_a']) for f in fingers] + [abs_current_floor_a])
    terminal_sum = sum(ext_i.values())
    kcl.update(terminal_current_sum_a=terminal_sum, current_scale_a=i_scale,
               normalisation='relative = max |residual| / max(|external currents|, |finger drain currents|, 1e-12 A)')
    kcl['max_relative'] = max(kcl['node_kcl_max_abs_a'], kcl['recovered_interior_kcl_max_abs_a'],
                              kcl['reduced_vs_original_port_current_max_abs_a'], abs(terminal_sum)) / i_scale
    # --- power
    p_ext = sum(ext_v[t] * ext_i[t] for t in ext_i)
    power = dict(P_external_w=p_ext, P_devices_w=p_dev_total)
    if problem.system is not None and v_full is not None:
        p_layers, p_vias = _passive_power(problem, v_full)
        power.update(P_metal_by_layer_w=p_layers, P_metals_w=sum(p_layers.values()), P_vias_w=p_vias)
    elif problem.reduction is not None:
        vp = np.array([V(p) for p in problem.reduction.ports])
        power.update(P_metals_w=float(vp @ problem.reduction.k_red @ vp), P_vias_w=0.0, P_metal_by_layer_w={},
                     note='No element blocks: passive power from the reduced operator (exact quadratic form).')
    else:
        power.update(P_metals_w=0.0, P_vias_w=0.0, P_metal_by_layer_w={})
    p_sum = power['P_metals_w'] + power['P_vias_w'] + p_dev_total
    p_scale = max(abs(p_ext), abs(power['P_metals_w']) + abs(power['P_vias_w']) + abs(p_dev_total), abs_power_floor_w)
    power.update(balance_abs_w=p_ext - p_sum, balance_relative=abs(p_ext - p_sum) / p_scale,
                 normalisation='relative = |P_ext - (P_metals + P_vias + sum P_dev)| / max(|P_ext|, sum |parts|, 1e-15 W)')
    # --- resistance and finger statistics
    i_d = ext_i.get('D'); vds_ext = ext_v['D'] - ext_v['S']
    ids = np.array([f['id_a'] for f in fingers])
    stats = dict(n=len(ids), min_a=float(ids.min()), max_a=float(ids.max()), mean_a=float(ids.mean()),
                 std_a=float(ids.std(ddof=0)), spread_relative=float((ids.max() - ids.min()) / ids.mean()) if ids.mean() else None,
                 cv=float(ids.std(ddof=0) / ids.mean()) if ids.mean() else None,
                 definitions='id = current into the drain-side pin of each finger; spread = (max - min) / mean; cv = std (population) / mean')
    res.update(external=dict(voltages_v=ext_v, currents_into_network_a=ext_i), fingers=fingers, finger_current_statistics=stats,
               kcl=kcl, power=power)
    diags, status = [], 'OK'
    if kcl['max_relative'] > rel_tol:
        status = 'CONSERVATION_FAILED'; diags.append(f'KCL relative error {kcl["max_relative"]:.2e} > {rel_tol}')
    if power['balance_relative'] > rel_tol:
        status = 'CONSERVATION_FAILED'; diags.append(f'Power balance relative error {power["balance_relative"]:.2e} > {rel_tol}')
    on_state = None
    psp = [f for f in fingers if f['kind'] == 'psp']
    if psp:
        vgt = [f['psp_opvars'].get('vgt') for f in psp]
        if any(v is None for v in vgt):
            on_state = None; diags.append('PSP vgt operating-point variable unavailable; on-state not verified.')
        else:
            on_state = min(vgt) >= vgt_min_v
        res['on_state_check'] = dict(criterion=f'every finger: PSP vgt = VGS - VTH >= {vgt_min_v} V (strong inversion)',
                                     min_vgt_v=min(v for v in vgt if v is not None) if any(v is not None for v in vgt) else None,
                                     saturated_fingers=[f['device_id'] for f in psp if f['psp_opvars'].get('vdss') is not None
                                                        and f['vds_v'] >= f['psp_opvars']['vdss']],
                                     on_state=on_state)
    r_on = None
    if status == 'OK':
        if i_d is None or abs(i_d) < current_floor_a:
            status = 'LOW_CURRENT'; diags.append(f'|I_D| below {current_floor_a:g} A: no finite on-resistance reported.')
        elif psp and on_state is False:
            status = 'NOT_ON_STATE'; diags.append('At least one finger is not in strong inversion: R_DS(on) is not reported.')
        elif vds_ext <= 0 or i_d <= 0:
            status = 'UNSUPPORTED_BIAS'; diags.append('Reverse conduction is not supported in this milestone.')
        else:
            r_on = vds_ext / i_d
    res['R_DS_on_ohm'] = r_on
    res['R_DS_on_definition'] = '(V_D,ext - V_S,ext) / I_D,ext with I_D,ext into the network at the external drain'
    if r_on is not None:
        i2 = i_d * i_d
        eq = dict(metals=power['P_metals_w'] / i2, vias=power['P_vias_w'] / i2, devices=p_dev_total / i2)
        eq.update({f'metal_{k}': v / i2 for k, v in power.get('P_metal_by_layer_w', {}).items()})
        gb = sum(ext_v[t] * ext_i[t] for t in ('G', 'B') if t in ext_i)
        res['energy_equivalent_resistance_ohm'] = dict(
            components=eq, sum_metals_vias_devices=eq['metals'] + eq['vias'] + eq['devices'],
            gate_body_supplied_power_w=gb, gate_body_term_ohm=gb / i2,
            identity='R_DS(on) = R_eq,metals + R_eq,vias + R_eq,devices - (V_G I_G + V_B I_B) / I_D^2 (V_S = 0)',
            identity_residual_ohm=r_on - (eq['metals'] + eq['vias'] + eq['devices'] - gb / i2))
    res['status'] = status
    res['diagnostics'] = diags
    res['timings_s'] = dict(timings or {}, total=time.perf_counter() - t_start)
    if v_full is not None:
        res['_v_full'] = v_full
    return res


def _passive_power(problem, v_full):
    system = problem.system
    v = np.nan_to_num(v_full if problem.system_index is None else v_full[problem.system_index])
    layers = {}
    for blk in system.element_blocks:
        ve = v[blk['map']][blk['tri']]
        gx = np.einsum('ij,ij->i', blk['bx'], ve); gy = np.einsum('ij,ij->i', blk['by'], ve)
        layers[blk['layer']] = layers.get(blk['layer'], 0.0) + float((blk['area'] * (gx * gx + gy * gy) / blk['sheet_rho']).sum())
    vias = float(sum(g * (v[i] - v[j]) ** 2 for i, j, g, _ in system.lumped))
    return layers, vias
