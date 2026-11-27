"""Interactive HTML/PDF Sign-Off & Verification Report Generator for Power Switches.

Produces standalone, zero-dependency, print-optimized HTML dashboards containing
electrical decomposition metrics, benchmark correlation, electromigration (EM) risk,
and electro-thermal self-heating evaluations with inline vector SVG charts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import html
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union


@dataclass
class SignOffReportData:
    """Consolidated sign-off verification data for power switch extraction reporting."""

    # Report & Device Metadata
    title: str = "Experimental Power Switch Report (NOT SIGN-OFF)"
    cell_name: str = "UNKNOWN"
    technology: str = "UNKNOWN"
    profile_id: str = ""
    timestamp: str = ""

    # Operating Bias & Temperature
    vgs_v: float = 0.0
    vds_v: float = 0.0
    temperature_c: float = 25.0

    # Extracted Device Geometry
    finger_count: int = 1
    drawn_width_um: float = 0.0
    drawn_length_um: float = 0.0
    total_width_um: float = 0.0
    channel_area_um2: float = 0.0
    active_area_um2: float = 0.0

    # Electrical Resistance Decomposition
    r_on_total_ohm: float = 0.0
    r_channel_ohm: float = 0.0
    r_parasitic_ohm: float = 0.0
    current_id_a: float = 0.0
    power_w: float = 0.0

    # Benchmark Correlation (Optional)
    benchmark_enabled: bool = False
    benchmark_device_id: str = ""
    r_measured_ohm: Optional[float] = None
    benchmark_error_percent: Optional[float] = None
    benchmark_tolerance_percent: float = 5.0
    benchmark_passed: Optional[bool] = None
    benchmark_source: str = ""

    # Electromigration (EM) Metrics (Optional)
    em_enabled: bool = False
    em_passed: bool = True
    j_peak_vol_ma_cm2: float = 0.0
    j_avg_vol_ma_cm2: float = 0.0
    j_max_limit_ma_cm2: float = 0.0
    current_crowding_factor: float = 1.0
    em_risk_tier: str = "SAFE"
    hotspots: List[Dict[str, Any]] = field(default_factory=list)

    # Electro-Thermal Self-Heating Metrics (Optional)
    thermal_enabled: bool = False
    r_cold_ohm: float = 0.0
    r_hot_ohm: float = 0.0
    delta_r_ohm: float = 0.0
    delta_r_percent: float = 0.0
    t_peak_c: float = 25.0
    t_avg_c: float = 25.0
    thermal_converged: bool = True
    thermal_runaway: bool = False
    thermal_iterations: int = 0

    # Diagnostic Notes
    notes: List[str] = field(default_factory=list)

    @classmethod
    def from_pipeline_result(
        cls,
        pipeline_result: Any,
        em_report: Optional[Any] = None,
        thermal_result: Optional[Any] = None,
        title: Optional[str] = None,
        notes: Optional[Sequence[str]] = None,
    ) -> SignOffReportData:
        """Create a SignOffReportData instance directly from pipeline and analyzer results."""
        geom = getattr(pipeline_result, "geometry", None)
        cell_name = getattr(geom, "cell_name", "UNKNOWN")
        tech_name = getattr(geom, "technology", "UNKNOWN")
        fingers = getattr(geom, "finger_count", 1)
        w_um = getattr(geom, "drawn_width_um", 0.0)
        l_um = getattr(geom, "drawn_length_um", 0.0)
        ch_area = getattr(geom, "channel_area_um2", w_um * l_um)
        act_area = getattr(geom, "active_area_um2", ch_area)
        tot_w = w_um

        bench = getattr(pipeline_result, "benchmark_comparison", None)
        bench_enabled = bench is not None
        bench_dev = getattr(bench, "device_id", "") if bench else ""
        r_meas = getattr(bench, "r_measured_ohm", None) if bench else None
        b_err = getattr(bench, "error_percent", None) if bench else None
        b_pass = getattr(bench, "is_within_tolerance", None) if bench else None
        b_src = getattr(bench, "reference_source", "") if bench else ""

        # EM Metrics
        em_enabled = em_report is not None
        em_passed = getattr(em_report, "passed_em", True) if em_report else True
        j_peak = getattr(em_report, "j_peak_vol_ma_cm2", 0.0) if em_report else 0.0
        j_avg = getattr(em_report, "j_avg_vol_ma_cm2", 0.0) if em_report else 0.0
        j_max = getattr(em_report, "j_max_limit_ma_cm2", 0.0) if em_report else 0.0
        ccf = getattr(em_report, "current_crowding_factor", 1.0) if em_report else 1.0

        risk_tier = "SAFE"
        if em_report:
            if not em_passed or getattr(em_report, "violation_count", 0) > 0:
                risk_tier = "VIOLATION"
            elif getattr(em_report, "warning_count", 0) > 0:
                risk_tier = "WARNING"

        hotspots_data: List[Dict[str, Any]] = []
        if em_report and hasattr(em_report, "hotspots"):
            for h in em_report.hotspots:
                hotspots_data.append({
                    "cluster_id": getattr(h, "cluster_id", 0),
                    "peak_j_vol_ma_cm2": getattr(h, "peak_j_vol_ma_cm2", 0.0),
                    "peak_location": getattr(h, "peak_location", (0.0, 0.0)),
                    "total_area_um2": getattr(h, "total_area_um2", 0.0),
                    "risk_tier": getattr(h, "risk_tier", "SAFE"),
                })

        # Thermal Metrics
        thermal_enabled = thermal_result is not None
        r_cold = getattr(thermal_result, "r_cold_ohm", getattr(pipeline_result, "r_on_total_ohm", 0.0)) if thermal_result else 0.0
        r_hot = getattr(thermal_result, "r_hot_ohm", r_cold) if thermal_result else r_cold
        d_r = getattr(thermal_result, "delta_r_ohm", r_hot - r_cold) if thermal_result else 0.0
        d_r_pct = getattr(thermal_result, "delta_r_percent", 0.0) if thermal_result else 0.0
        t_peak = getattr(thermal_result, "t_peak_c", getattr(pipeline_result, "temperature_c", 25.0)) if thermal_result else 25.0
        t_avg = getattr(thermal_result, "t_avg_c", t_peak) if thermal_result else t_peak
        t_conv = getattr(thermal_result, "converged", True) if thermal_result else True
        t_runaway = getattr(thermal_result, "thermal_runaway", False) if thermal_result else False
        t_iters = getattr(thermal_result, "iterations", 1) if thermal_result else 1

        import json
        all_notes = ["EXPERIMENTAL / NOT SIGN-OFF",
                     "Classification: " + str(getattr(pipeline_result,"classification","unvalidated")),
                     "Provenance: " + json.dumps(getattr(pipeline_result,"provenance",{}),sort_keys=True)]
        all_notes.extend(list(notes) if notes else [])
        summary = getattr(pipeline_result, "summary", [])
        if summary:
            all_notes.extend(summary)

        return cls(
            title=title or "Experimental Power Switch Report (NOT SIGN-OFF)",
            cell_name=cell_name,
            technology=tech_name,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            vgs_v=float(getattr(pipeline_result, "vgs_applied_V", 0.0)),
            vds_v=float(getattr(pipeline_result, "voltage_vds_V", 0.0)),
            temperature_c=float(getattr(pipeline_result, "temperature_c", 25.0)),
            finger_count=int(fingers),
            drawn_width_um=float(w_um),
            drawn_length_um=float(l_um),
            total_width_um=float(tot_w),
            channel_area_um2=float(ch_area),
            active_area_um2=float(act_area),
            r_on_total_ohm=float(getattr(pipeline_result, "r_on_total_ohm", 0.0)),
            r_channel_ohm=float(getattr(pipeline_result, "r_channel_ohm", 0.0)),
            r_parasitic_ohm=float(getattr(pipeline_result, "r_parasitic_ohm", 0.0)),
            current_id_a=float(getattr(pipeline_result, "current_id_A", 0.0)),
            power_w=float(getattr(pipeline_result, "power_W", 0.0)),
            benchmark_enabled=bench_enabled,
            benchmark_device_id=bench_dev,
            r_measured_ohm=r_meas,
            benchmark_error_percent=b_err,
            benchmark_passed=b_pass,
            benchmark_source=b_src,
            em_enabled=em_enabled,
            em_passed=em_passed,
            j_peak_vol_ma_cm2=j_peak,
            j_avg_vol_ma_cm2=j_avg,
            j_max_limit_ma_cm2=j_max,
            current_crowding_factor=ccf,
            em_risk_tier=risk_tier,
            hotspots=hotspots_data,
            thermal_enabled=thermal_enabled,
            r_cold_ohm=r_cold,
            r_hot_ohm=r_hot,
            delta_r_ohm=d_r,
            delta_r_percent=d_r_pct,
            t_peak_c=t_peak,
            t_avg_c=t_avg,
            thermal_converged=t_conv,
            thermal_runaway=t_runaway,
            thermal_iterations=t_iters,
            notes=all_notes,
        )


class SignOffReportGenerator:
    """Renders comprehensive, self-contained HTML/PDF sign-off dashboards with vector SVG charts."""

    @classmethod
    def render_resistance_svg(cls, data: SignOffReportData) -> str:
        """Render a modern inline SVG horizontal stacked bar chart showing resistance decomposition."""
        r_total = data.r_on_total_ohm
        r_ch = data.r_channel_ohm
        r_par = data.r_parasitic_ohm

        if r_total > 0:
            pct_ch = (r_ch / r_total) * 100.0
            pct_par = (r_par / r_total) * 100.0
        else:
            pct_ch = 100.0
            pct_par = 0.0

        bar_width = 560
        bar_height = 36
        start_x = 20
        start_y = 20

        w_ch = max(0.0, min(bar_width, bar_width * (pct_ch / 100.0)))
        w_par = max(0.0, bar_width - w_ch)

        # SVG markup
        svg = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 130" width="100%" height="130" class="svg-chart">',
            f'  <defs>',
            f'    <linearGradient id="chGrad" x1="0%" y1="0%" x2="100%" y2="0%">',
            f'      <stop offset="0%" stop-color="#2563eb" />',
            f'      <stop offset="100%" stop-color="#3b82f6" />',
            f'    </linearGradient>',
            f'    <linearGradient id="parGrad" x1="0%" y1="0%" x2="100%" y2="0%">',
            f'      <stop offset="0%" stop-color="#d97706" />',
            f'      <stop offset="100%" stop-color="#f59e0b" />',
            f'    </linearGradient>',
            f'    <clipPath id="barClip">',
            f'      <rect x="{start_x}" y="{start_y}" width="{bar_width}" height="{bar_height}" rx="6" />',
            f'    </clipPath>',
            f'  </defs>',
            f'  <rect x="{start_x}" y="{start_y}" width="{bar_width}" height="{bar_height}" rx="6" fill="#e2e8f0" stroke="#cbd5e1" stroke-width="1" />',
            f'  <g clip-path="url(#barClip)">',
            f'    <rect x="{start_x}" y="{start_y}" width="{w_ch:.2f}" height="{bar_height}" fill="url(#chGrad)" />',
            f'    <rect x="{start_x + w_ch:.2f}" y="{start_y}" width="{w_par:.2f}" height="{bar_height}" fill="url(#parGrad)" />',
            f'  </g>',
        ]

        # Inner text if bar wide enough
        if w_ch > 70:
            svg.append(f'  <text x="{start_x + w_ch / 2.0:.1f}" y="{start_y + 22}" fill="#ffffff" font-size="13" font-family="Segoe UI, Roboto, sans-serif" font-weight="600" text-anchor="middle">{pct_ch:.1f}%</text>')
        if w_par > 70:
            svg.append(f'  <text x="{start_x + w_ch + w_par / 2.0:.1f}" y="{start_y + 22}" fill="#ffffff" font-size="13" font-family="Segoe UI, Roboto, sans-serif" font-weight="600" text-anchor="middle">{pct_par:.1f}%</text>')

        # Legend and absolute numbers below bar
        svg.extend([
            f'  <g transform="translate({start_x}, 80)" font-family="Segoe UI, Roboto, sans-serif" font-size="12">',
            f'    <circle cx="6" cy="6" r="6" fill="#2563eb" />',
            f'    <text x="20" y="10" fill="#334155" font-weight="500">Intrinsic Channel: <tspan font-weight="700">{r_ch:.4f} Ω</tspan> ({pct_ch:.1f}%)</text>',
            f'    <circle cx="320" cy="6" r="6" fill="#d97706" />',
            f'    <text x="334" y="10" fill="#334155" font-weight="500">Parasitic Metal &amp; Vias: <tspan font-weight="700">{r_par:.4f} Ω</tspan> ({pct_par:.1f}%)</text>',
            f'  </g>',
            f'</svg>',
        ])
        return "\n".join(svg)

    @classmethod
    def render_em_gauge_svg(cls, data: SignOffReportData) -> str:
        """Render an inline SVG gauge for Electromigration current density and peak ratio."""
        j_peak = data.j_peak_vol_ma_cm2
        j_limit = data.j_max_limit_ma_cm2 if data.j_max_limit_ma_cm2 > 0 else 1.0
        ratio = (j_peak / j_limit) if j_limit > 0 else 0.0

        bar_width = 360
        bar_height = 20
        start_x = 20
        start_y = 24

        fill_width = min(bar_width, bar_width * min(1.5, ratio) / 1.5)
        color = "#10b981" if ratio <= 0.8 else ("#f59e0b" if ratio <= 1.0 else "#ef4444")

        limit_x = start_x + bar_width * (1.0 / 1.5)

        svg = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 80" width="100%" height="80" class="svg-chart">',
            f'  <rect x="{start_x}" y="{start_y}" width="{bar_width}" height="{bar_height}" rx="4" fill="#e2e8f0" />',
            f'  <rect x="{start_x}" y="{start_y}" width="{fill_width:.2f}" height="{bar_height}" rx="4" fill="{color}" />',
            f'  <line x1="{limit_x:.1f}" y1="{start_y - 4}" x2="{limit_x:.1f}" y2="{start_y + bar_height + 4}" stroke="#b91c1c" stroke-width="2" stroke-dasharray="3,2" />',
            f'  <text x="{limit_x:.1f}" y="{start_y - 8}" fill="#b91c1c" font-size="10" font-family="Segoe UI, Roboto, sans-serif" font-weight="700" text-anchor="middle">Jmax Limit ({j_limit:.2f})</text>',
            f'  <text x="{start_x}" y="{start_y + bar_height + 18}" fill="#64748b" font-size="11" font-family="Segoe UI, Roboto, sans-serif">0 MA/cm²</text>',
            f'  <text x="{start_x + bar_width}" y="{start_y + bar_height + 18}" fill="#64748b" font-size="11" font-family="Segoe UI, Roboto, sans-serif" text-anchor="end">{1.5 * j_limit:.2f} MA/cm²</text>',
            f'</svg>',
        ]
        return "\n".join(svg)

    @classmethod
    def generate_html(cls, data: SignOffReportData) -> str:
        """Produce a complete, self-contained, interactive HTML dashboard string."""
        resistance_svg = cls.render_resistance_svg(data)
        em_gauge_svg = cls.render_em_gauge_svg(data) if data.em_enabled else ""

        # Status badge determination
        overall_status = "PASS"
        status_class = "badge-pass"

        if data.thermal_enabled and (data.thermal_runaway or not data.thermal_converged):
            overall_status = "RUNAWAY"
            status_class = "badge-fail"
        elif data.em_enabled and not data.em_passed:
            overall_status = "EM VIOLATION"
            status_class = "badge-fail"
        elif data.benchmark_enabled and data.benchmark_passed is False:
            overall_status = "BENCHMARK FAIL"
            status_class = "badge-fail"
        elif data.em_enabled and data.em_risk_tier == "WARNING":
            overall_status = "WARNING"
            status_class = "badge-warn"

        pct_ch = (data.r_channel_ohm / data.r_on_total_ohm * 100.0) if data.r_on_total_ohm > 0 else 0.0
        pct_par = (data.r_parasitic_ohm / data.r_on_total_ohm * 100.0) if data.r_on_total_ohm > 0 else 0.0

        # Construct Notes HTML
        notes_html = ""
        if data.notes:
            items = "".join(f"<li>{html.escape(str(n))}</li>" for n in data.notes)
            notes_html = f"""
            <div class="card">
                <h3>Extraction &amp; Diagnostic Notes</h3>
                <ul class="notes-list">{items}</ul>
            </div>
            """

        # Construct Benchmark Card HTML
        benchmark_html = ""
        if data.benchmark_enabled:
            b_status_cls = "badge-pass" if data.benchmark_passed else "badge-fail"
            b_status_lbl = "PASS" if data.benchmark_passed else "FAIL"
            err_str = f"{data.benchmark_error_percent:+.2f}%" if data.benchmark_error_percent is not None else "N/A"
            r_meas_str = f"{data.r_measured_ohm:.4f} Ω" if data.r_measured_ohm is not None else "N/A"

            benchmark_html = f"""
            <div class="card">
                <div class="card-header">
                    <h3>Benchmark Validation Correlation (IC-CAP MDM)</h3>
                    <span class="badge {b_status_cls}">{b_status_lbl}</span>
                </div>
                <table class="data-table">
                    <thead>
                        <tr>
                            <th>Parameter</th>
                            <th>Reference Value</th>
                            <th>Extracted Value</th>
                            <th>Relative Error</th>
                            <th>Tolerance Target</th>
                        </tr>
                    </thead>
                    <tbody>
                        <tr>
                            <td><strong>Secant RON (VDS/ID)</strong></td>
                            <td>{r_meas_str}</td>
                            <td>{data.r_on_total_ohm:.4f} Ω</td>
                            <td><strong class="{b_status_cls}-text">{err_str}</strong></td>
                            <td>&le; {data.benchmark_tolerance_percent:.1f}%</td>
                        </tr>
                    </tbody>
                </table>
                <p class="citation-text"><strong>Reference Device:</strong> {html.escape(data.benchmark_device_id or "N/A")} | <strong>Source:</strong> {html.escape(data.benchmark_source or "Measured Characterization Data")}</p>
            </div>
            """

        # Construct Electromigration Card HTML
        em_html = ""
        if data.em_enabled:
            em_cls = "badge-pass" if data.em_passed else "badge-fail"
            if data.em_risk_tier == "WARNING":
                em_cls = "badge-warn"

            hotspot_rows = ""
            if data.hotspots:
                for h in data.hotspots:
                    loc = h.get("peak_location", (0.0, 0.0))
                    h_tier = h.get("risk_tier", "SAFE")
                    h_cls = "badge-pass" if h_tier == "SAFE" else ("badge-warn" if h_tier == "WARNING" else "badge-fail")
                    hotspot_rows += f"""
                    <tr>
                        <td>Cluster #{h.get('cluster_id', 0)}</td>
                        <td>({loc[0]:.2f}, {loc[1]:.2f}) µm</td>
                        <td>{h.get('total_area_um2', 0.0):.2f} µm²</td>
                        <td><strong>{h.get('peak_j_vol_ma_cm2', 0.0):.3f} MA/cm²</strong></td>
                        <td><span class="badge {h_cls}">{h_tier}</span></td>
                    </tr>
                    """
            else:
                hotspot_rows = "<tr><td colspan='5' class='empty-cell'>No current crowding hotspots detected above baseline threshold.</td></tr>"

            em_html = f"""
            <div class="card">
                <div class="card-header">
                    <h3>Electromigration (EM) &amp; Current Crowding Analysis</h3>
                    <span class="badge {em_cls}">{data.em_risk_tier}</span>
                </div>
                <div class="grid-2">
                    <div>
                        <table class="data-table">
                            <tbody>
                                <tr><td><strong>Peak Current Density (Jpeak)</strong></td><td>{data.j_peak_vol_ma_cm2:.3f} MA/cm²</td></tr>
                                <tr><td><strong>Average Current Density (Javg)</strong></td><td>{data.j_avg_vol_ma_cm2:.3f} MA/cm²</td></tr>
                                <tr><td><strong>PDK Design Rule Limit (Jmax)</strong></td><td>{data.j_max_limit_ma_cm2:.2f} MA/cm²</td></tr>
                                <tr><td><strong>Current Crowding Factor (CCF)</strong></td><td><strong>{data.current_crowding_factor:.2f}x</strong></td></tr>
                            </tbody>
                        </table>
                    </div>
                    <div class="chart-container">
                        <div class="chart-title">Current Density vs Jmax Limit</div>
                        {em_gauge_svg}
                    </div>
                </div>
                <h4>Detected Current Crowding Clusters</h4>
                <table class="data-table">
                    <thead>
                        <tr>
                            <th>Cluster ID</th>
                            <th>Peak Coordinate (X, Y)</th>
                            <th>Cluster Area</th>
                            <th>Peak Current Density</th>
                            <th>Risk Tier</th>
                        </tr>
                    </thead>
                    <tbody>
                        {hotspot_rows}
                    </tbody>
                </table>
            </div>
            """

        # Construct Electro-Thermal Card HTML
        thermal_html = ""
        if data.thermal_enabled:
            t_cls = "badge-fail" if data.thermal_runaway else ("badge-pass" if data.thermal_converged else "badge-warn")
            t_status = "RUNAWAY" if data.thermal_runaway else ("CONVERGED" if data.thermal_converged else "UNCONVERGED")

            thermal_html = f"""
            <div class="card">
                <div class="card-header">
                    <h3>Electro-Thermal Coupled Resistance &amp; Self-Heating</h3>
                    <span class="badge {t_cls}">{t_status}</span>
                </div>
                <table class="data-table">
                    <thead>
                        <tr>
                            <th>Cold Resistance (Rcold)</th>
                            <th>Hot Resistance (Rhot)</th>
                            <th>Thermal Degradation (&Delta;R)</th>
                            <th>Peak Temp (Tpeak)</th>
                            <th>Avg Temp (Tavg)</th>
                            <th>Iterations</th>
                        </tr>
                    </thead>
                    <tbody>
                        <tr>
                            <td>{data.r_cold_ohm:.4f} Ω</td>
                            <td><strong>{data.r_hot_ohm:.4f} Ω</strong></td>
                            <td><strong class="{t_cls}-text">+{data.delta_r_ohm:.4f} Ω (+{data.delta_r_percent:.2f}%)</strong></td>
                            <td>{data.t_peak_c:.1f} °C</td>
                            <td>{data.t_avg_c:.1f} °C</td>
                            <td>{data.thermal_iterations}</td>
                        </tr>
                    </tbody>
                </table>
            </div>
            """

        # HTML Page Template
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{html.escape(data.title)} - {html.escape(data.cell_name)}</title>
    <style>
        :root {{
            --primary: #2563eb;
            --primary-dark: #1d4ed8;
            --primary-light: #eff6ff;
            --success: #10b981;
            --success-light: #ecfdf5;
            --warning: #f59e0b;
            --warning-light: #fffbeb;
            --danger: #ef4444;
            --danger-light: #fef2f2;
            --bg: #f8fafc;
            --card-bg: #ffffff;
            --border: #e2e8f0;
            --text-main: #0f172a;
            --text-muted: #64748b;
        }}

        * {{
            box-sizing: border-box;
            margin: 0;
            padding: 0;
        }}

        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
            background-color: var(--bg);
            color: var(--text-main);
            line-height: 1.5;
            padding: 30px 20px;
        }}

        .container {{
            max-width: 1040px;
            margin: 0 auto;
        }}

        header {{
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            padding-bottom: 24px;
            border-bottom: 2px solid var(--border);
            margin-bottom: 28px;
        }}

        .header-title h1 {{
            font-size: 26px;
            font-weight: 700;
            color: var(--text-main);
            margin-bottom: 4px;
        }}

        .header-title p {{
            font-size: 14px;
            color: var(--text-muted);
        }}

        .header-meta {{
            text-align: right;
        }}

        .print-btn {{
            background-color: var(--primary);
            color: #ffffff;
            border: none;
            padding: 8px 16px;
            font-size: 13px;
            font-weight: 600;
            border-radius: 6px;
            cursor: pointer;
            transition: background 0.2s;
            margin-bottom: 6px;
        }}

        .print-btn:hover {{
            background-color: var(--primary-dark);
        }}

        .timestamp {{
            font-size: 12px;
            color: var(--text-muted);
        }}

        /* Metrics Grid */
        .metrics-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
            gap: 16px;
            margin-bottom: 24px;
        }}

        .metric-card {{
            background: var(--card-bg);
            padding: 18px 20px;
            border-radius: 8px;
            border: 1px solid var(--border);
            box-shadow: 0 1px 3px rgba(0,0,0,0.04);
        }}

        .metric-label {{
            font-size: 12px;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.5px;
            color: var(--text-muted);
            margin-bottom: 6px;
        }}

        .metric-value {{
            font-size: 24px;
            font-weight: 700;
            color: var(--text-main);
        }}

        .metric-sub {{
            font-size: 12px;
            color: var(--text-muted);
            margin-top: 4px;
        }}

        /* Cards */
        .card {{
            background: var(--card-bg);
            border-radius: 8px;
            border: 1px solid var(--border);
            box-shadow: 0 1px 3px rgba(0,0,0,0.04);
            padding: 24px;
            margin-bottom: 24px;
        }}

        .card-header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 16px;
        }}

        .card h3 {{
            font-size: 18px;
            font-weight: 600;
            color: var(--text-main);
        }}

        .card h4 {{
            font-size: 14px;
            font-weight: 600;
            color: var(--text-main);
            margin: 20px 0 10px 0;
        }}

        /* Badges */
        .badge {{
            display: inline-block;
            padding: 4px 10px;
            font-size: 12px;
            font-weight: 700;
            border-radius: 20px;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }}

        .badge-pass {{
            background-color: var(--success-light);
            color: var(--success);
            border: 1px solid rgba(16, 185, 129, 0.3);
        }}

        .badge-warn {{
            background-color: var(--warning-light);
            color: var(--warning);
            border: 1px solid rgba(245, 158, 11, 0.3);
        }}

        .badge-fail {{
            background-color: var(--danger-light);
            color: var(--danger);
            border: 1px solid rgba(239, 68, 68, 0.3);
        }}

        .badge-pass-text {{ color: var(--success); }}
        .badge-warn-text {{ color: var(--warning); }}
        .badge-fail-text {{ color: var(--danger); }}

        /* Tables */
        .data-table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 13px;
        }}

        .data-table th, .data-table td {{
            padding: 10px 14px;
            text-align: left;
            border-bottom: 1px solid var(--border);
        }}

        .data-table th {{
            background-color: #f8fafc;
            color: var(--text-muted);
            font-weight: 600;
            text-transform: uppercase;
            font-size: 11px;
            letter-spacing: 0.5px;
        }}

        .data-table tr:last-child td {{
            border-bottom: none;
        }}

        .data-table tr:hover td {{
            background-color: #f8fafc;
        }}

        .empty-cell {{
            text-align: center;
            color: var(--text-muted);
            padding: 18px !important;
            font-style: italic;
        }}

        /* Layout helpers */
        .grid-2 {{
            display: grid;
            grid-template-columns: 1fr 1fr;
            gap: 20px;
            align-items: center;
        }}

        .chart-container {{
            background: #f8fafc;
            padding: 16px;
            border-radius: 6px;
            border: 1px solid var(--border);
        }}

        .chart-title {{
            font-size: 12px;
            font-weight: 600;
            color: var(--text-muted);
            margin-bottom: 8px;
            text-transform: uppercase;
        }}

        .svg-chart {{
            display: block;
            margin: 0 auto;
        }}

        .notes-list {{
            padding-left: 20px;
            font-size: 13px;
            color: #334155;
        }}

        .notes-list li {{
            margin-bottom: 6px;
        }}

        .citation-text {{
            font-size: 12px;
            color: var(--text-muted);
            margin-top: 12px;
            line-height: 1.4;
        }}

        footer {{
            text-align: center;
            font-size: 12px;
            color: var(--text-muted);
            padding-top: 24px;
            border-top: 1px solid var(--border);
            margin-top: 40px;
        }}

        /* Print Media Styles */
        @media print {{
            body {{
                background-color: #ffffff;
                color: #000000;
                padding: 0;
            }}
            .container {{
                max-width: 100%;
            }}
            .print-btn {{
                display: none;
            }}
            .card {{
                box-shadow: none;
                border: 1px solid #cbd5e1;
                page-break-inside: avoid;
            }}
            .metric-card {{
                box-shadow: none;
                border: 1px solid #cbd5e1;
            }}
        }}
    </style>
</head>
<body>
<div style="padding:12px;background:#fff3cd;color:#593f00;font-weight:bold">RESEARCH OUTPUT / NOT SIGN-OFF. Calibration consistency and numerical convergence do not establish silicon predictive accuracy.</div>
    <div class="container">
        <header>
            <div class="header-title">
                <h1>{html.escape(data.title)}</h1>
                <p>Layout Cell: <strong>{html.escape(data.cell_name)}</strong> &bull; Technology: <strong>{html.escape(data.technology)}</strong></p>
            </div>
            <div class="header-meta">
                <button class="print-btn" onclick="window.print()">Print / Export PDF</button>
                <div class="timestamp">Generated: {html.escape(data.timestamp)}</div>
            </div>
        </header>

        <!-- KPI Summary Grid -->
        <section class="metrics-grid">
            <div class="metric-card">
                <div class="metric-label">Total On-Resistance (RON)</div>
                <div class="metric-value">{data.r_on_total_ohm:.4f} &Omega;</div>
                <div class="metric-sub">Channel: {data.r_channel_ohm:.4f} &Omega; ({pct_ch:.1f}%)</div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Drain Current (ID)</div>
                <div class="metric-value">{data.current_id_a * 1e3:.2f} mA</div>
                <div class="metric-sub">Bias: VDS = {data.vds_v:.2f} V, VGS = {data.vgs_v:.2f} V</div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Dissipated Power</div>
                <div class="metric-value">{data.power_w * 1e3:.2f} mW</div>
                <div class="metric-sub">Operating Temp: {data.temperature_c:.1f} &deg;C</div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Model Check Status (not sign-off)</div>
                <div class="metric-value"><span class="badge {status_class}">{overall_status}</span></div>
                <div class="metric-sub">Device Width: {data.total_width_um:.1f} &mu;m ({data.finger_count} fingers)</div>
            </div>
        </section>

        <!-- Resistance Breakdown Card -->
        <section class="card">
            <div class="card-header">
                <h3>Electrical Resistance Decomposition</h3>
                <span class="badge badge-pass">RON = {data.r_on_total_ohm:.4f} &Omega;</span>
            </div>
            <div style="margin-bottom: 20px;">
                {resistance_svg}
            </div>
            <table class="data-table">
                <thead>
                    <tr>
                        <th>Resistance Component</th>
                        <th>Electrical Model</th>
                        <th>Absolute Resistance</th>
                        <th>Fraction of RON</th>
                        <th>Dissipated Power</th>
                    </tr>
                </thead>
                <tbody>
                    <tr>
                        <td><strong>Intrinsic Channel Resistance (Rchannel)</strong></td>
                        <td>MOSFET Compact Scaling Formulation</td>
                        <td>{data.r_channel_ohm:.4f} &Omega;</td>
                        <td><strong>{pct_ch:.2f}%</strong></td>
                        <td>{(data.current_id_a ** 2 * data.r_channel_ohm) * 1e3:.2f} mW</td>
                    </tr>
                    <tr>
                        <td><strong>Extrinsic Parasitic Resistance (Rparasitic)</strong></td>
                        <td>2D/3D Conductor Mesh &amp; Via Plugs</td>
                        <td>{data.r_parasitic_ohm:.4f} &Omega;</td>
                        <td><strong>{pct_par:.2f}%</strong></td>
                        <td>{(data.current_id_a ** 2 * data.r_parasitic_ohm) * 1e3:.2f} mW</td>
                    </tr>
                    <tr style="background-color: #f1f5f9; font-weight: 700;">
                        <td>Total Device On-Resistance (RON)</td>
                        <td>Coupled Electro-Geometric Solution</td>
                        <td>{data.r_on_total_ohm:.4f} &Omega;</td>
                        <td>100.00%</td>
                        <td>{data.power_w * 1e3:.2f} mW</td>
                    </tr>
                </tbody>
            </table>
        </section>

        <!-- Device Geometry & Operating Conditions Card -->
        <section class="card">
            <div class="card-header">
                <h3>Extracted Layout Geometry &amp; Operating Bias</h3>
            </div>
            <div class="grid-2">
                <table class="data-table">
                    <tbody>
                        <tr><td><strong>Target Layout Cell</strong></td><td>{html.escape(data.cell_name)}</td></tr>
                        <tr><td><strong>PDK Technology Profile</strong></td><td>{html.escape(data.technology)}</td></tr>
                        <tr><td><strong>Transistor Fingers</strong></td><td>{data.finger_count}</td></tr>
                        <tr><td><strong>Finger Width (W)</strong></td><td>{data.drawn_width_um:.3f} &mu;m</td></tr>
                        <tr><td><strong>Channel Length (L)</strong></td><td>{data.drawn_length_um:.3f} &mu;m</td></tr>
                    </tbody>
                </table>
                <table class="data-table">
                    <tbody>
                        <tr><td><strong>Total Device Width (Wtot)</strong></td><td>{data.total_width_um:.2f} &mu;m</td></tr>
                        <tr><td><strong>Total Channel Area</strong></td><td>{data.channel_area_um2:.2f} &mu;m²</td></tr>
                        <tr><td><strong>Gate-Source Bias (VGS)</strong></td><td>{data.vgs_v:.3f} V</td></tr>
                        <tr><td><strong>Drain-Source Bias (VDS)</strong></td><td>{data.vds_v:.3f} V</td></tr>
                        <tr><td><strong>Ambient Temperature (T)</strong></td><td>{data.temperature_c:.1f} &deg;C</td></tr>
                    </tbody>
                </table>
            </div>
        </section>

        <!-- Benchmark Correlation (if enabled) -->
        {benchmark_html}

        <!-- Electromigration (if enabled) -->
        {em_html}

        <!-- Electro-Thermal Self Heating (if enabled) -->
        {thermal_html}

        <!-- Diagnostic Notes (if present) -->
        {notes_html}

        <footer>
            <p>Generated by <strong>klayout-power-switch-extractor</strong> &bull; Experimental research report; physical validation pending</p>
        </footer>
    </div>
</body>
</html>
"""

    @classmethod
    def save_html(cls, data: SignOffReportData, output_path: Union[str, Path]) -> Path:
        """Render the HTML report and write it to the specified file path."""
        p = Path(output_path).resolve()
        p.parent.mkdir(parents=True, exist_ok=True)
        content = cls.generate_html(data)
        p.write_text(content, encoding="utf-8")
        return p
