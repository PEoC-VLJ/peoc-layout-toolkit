# KLayout power-transistor resistance extractor (IHP SG13G2) — 0.5.0rc2

Marker-defined effective resistance and MOSFET R_DS(on) from real GDS layouts (full 2-D sheet FEM of the metal stack,
lumped vias, official LVS + PSP 103.6 via ngspice), current density / Joule power / EM screening with native KLayout 2.5D,
and constrained Metal3 shape optimisation for a supported power-switch family. Academic research tool: not silicon-validated,
not a sign-off tool (see *Model scope / help* in the dialog).

**Start here: [`docs/DELIVERY.md`](docs/DELIVERY.md)** (install, demonstration, examples, results, limitations, revision).

| | |
|---|---|
| Install (one file) | copy `resources/PEoC_Probe_Resistance.lym` to `%USERPROFILE%\KLayout\pymacros\`, set user variable `PEOC_REPO` to this folder, restart KLayout |
| Open | `Tools > Power-transistor resistance extractor (...)` on an open layout |
| Check the PSP runtime | `python tools/runtime/verify_psp_runtime.py` |
| First example | `docs/SA-008/USER_GUIDE.md`, section 2 (expected R = 8.171 Ω) |
| Demonstration | `docs/SA-008/DEMO_GUIDE.md` |
| Release notes, compatibility, rollback | `docs/SA-008/RELEASE_NOTES.md` |
| Examples and exercises | `Examples/README.md` |
| Scientific record | `docs/SA-008/REPORT.md` and the earlier milestone reports in `docs/`, `docs/ai/STATUS.md` |

---

*Historical dev6 notes (Spanish), kept unchanged:*

# PEoC Layout Toolkit — 0.4.0.dev6

Fuente canónica de desarrollo dev6. Las releases ZIP existentes se conservan como respaldo; no se han borrado históricos en esta iteración.

En el repositorio, los únicos archivos de la raíz son `README.md`, `pyproject.toml` y `.gitignore`.

## Organización

| Ruta | Uso |
|---|---|
| `src/` | Módulos activos de la aplicación KLayout, conservando sus nombres de importación. |
| `resources/` | Macro de entrada, metadatos KLayout y configuración inicial. |
| `requirements/` | Dependencias de validación y benchmarks. |
| `klayout_power_switch_extractor/` | Geometría, redes, PSP–PEX, resolución y reporting modular. |
| `tests/`, `Testing/` | Pruebas activas; `tests/native/` contiene macros de regresión KLayout. |
| `tools/` | Compilación PSP, benchmarks y automatización; los scripts de backend históricos siguen siendo dependencias activas, no copias del plug-in. |
| `docs/` | Guías actuales y evidencias científicas de referencia utilizadas por las pruebas. |
| `Examples/` | GDS originales y fixtures construidos identificados por separado. |
| `peoc_profiles/` | Perfiles tecnológicos; se conservan los personalizados. |
| `IHP-Open-PDK-main/`, `third_party/` | PDK y cierres oficiales fijados por hashes. |
| `validation/dev4/` | Runtime PSP activo (ngspice, OpenVAF y OSDI); el nombre indica su origen, no una versión antigua del plug-in. |
| `dist/` | Release actual y SHA-256; releases anteriores conservadas. |

## Desarrollo y prueba

```
python -m pytest Testing tests -q
python tools/packaging/build_dist.py
```

El empaquetador adapta `src/` y `tests/native/` al formato instalable de KLayout.
No se necesitan versiones antiguas ni una carpeta Plugins. Los instaladores y el gestor de versiones están en `tools/install/`; las herramientas CLI, en `tools/cli/`.

El gestor se abre con `tools\install\gestor_peoc.bat` y encuentra el ZIP en `dist/`.
El ZIP mantiene el formato plano instalable de KLayout. Para probarlo, extráelo
en una carpeta de pruebas separada y ejecuta allí `install.bat -Destination C:\PEoC-tests\home`.
El repositorio usa `pyproject.toml` declarativo; ya no necesita `setup.py`.

La instalación se realiza desde el ZIP extraído en un destino aislado. No se ha
alterado la instalación real de KLayout. Instrucciones: [docs/DEV5_INSTALL.md](docs/DEV5_INSTALL.md).

## Alcance físico

El GDS original `Examples/1.gds` permanece intacto y OPEN por Source Metal2 sin
conexión. El circuito construido de cinco vías demuestra diez instancias PSP
independientes, con excitaciones G/B y acceso Contact idealizados explícitamente.
No constituye validación con silicio ni un R_ON experimental del original.
Detalles: [docs/DEV5_MULTIFINGER.md](docs/DEV5_MULTIFINGER.md).

Los resultados de pruebas anteriores documentan el estado previo a la reorganización.
La verificación de la organización actual está en `docs/MINIMAL_ROOT_VALIDATION.md`.
El inventario de borrados y traslados está en `docs/PROJECT_ORGANIZATION.json`.

Migración segura y correcciones del gestor: [docs/INSTALLATION_MIGRATION.md](docs/INSTALLATION_MIGRATION.md).
