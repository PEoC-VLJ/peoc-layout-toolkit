# Verificación de la reorganización de dev5

La última versión funcional sigue siendo 0.4.0.dev5. Esta revisión reorganiza las
fuentes y retira históricos; el ZIP se reconstruye con un SHA-256 nuevo.

- Python: **253 passed, 3 deselected, 8 warnings, 8 subtests passed in 967.84 s**.
  Se excluyeron los dos tests PowerShell y el ciclo completo adicional de instalación
  antes/después de pytest; no se declaran ejecutados en esta revisión. Los tests
  Python de despliegue, propiedad de archivos, perfiles y rollback sí pasaron.
- KLayout 0.30.12: siete comprobaciones aprobadas en viewer y siete en editor,
  desde directorios aislados fuera de OneDrive, con diez PSP reales, exportación,
  cambios de Gate bias, original OPEN y cierre/reapertura. El primer intento dentro
  de OneDrive terminó sin informe; su causa no se ha demostrado. El gesto físico
  Shift no se ejecutó. Logs de los intentos definitivos: verification/native_*.json.
- Paquete Python: wheel generado correctamente desde src/, con los módulos UI y
  perfiles tecnológicos incluidos. No se instaló nada en el Python de KLayout.
- El GDS IHP S540_S565 se conserva en una única ubicación canónica bajo
  IHP-Open-PDK-main. Se restauró y verificó por SHA-256 desde el snapshot temporal
  tras detectar su ausencia durante la limpieza. La prueba apunta a esa ubicación.
- No se han cambiado parámetros físicos, modelos PSP, GDS original ni perfiles
  personalizados. Los datos y PDKs retenidos se verificaron contra sus hashes previos.

Los resultados nativos no equivalen a DRC limpio ni a validación con silicio. El
Source Metal2 del 1.gds original permanece desconectado. Los fixtures construidos
y las idealizaciones de Contact y G/B mantienen su identificación explícita.

El registro PROJECT_ORGANIZATION.json detalla los traslados y borrados permanentes
autorizados por el usuario. Las carpetas de evidencia científica con nombres dev3
o dev4 contienen benchmarks de referencia activos, no versiones del plug-in.
