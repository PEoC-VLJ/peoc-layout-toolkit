# Verificación de la raíz mínima — 0.4.0.dev5

La raíz del repositorio conserva únicamente README.md, pyproject.toml y .gitignore.
MINIMAL_ROOT.json registra los traslados. setup.py se eliminó y la configuración de
setuptools es declarativa en pyproject.toml. No se modificaron los modelos físicos.

- 42 pruebas dirigidas de instalación, rollback, interfaz, metadatos y ejecución
  desde otro directorio: aprobadas en 128.09 s, un aviso educativo conocido.
- 17 pruebas repetidas tras reforzar la detección repositorio/ZIP: aprobadas en 3.24 s.
- El gestor PowerShell encuentra dist/ desde tools/install y cancela sin crear el
  destino ni modificar una instalación. No se han tocado perfiles reales de KLayout.
- Wheel construido sin setup.py; contiene los módulos UI y perfiles del paquete.
- KLayout 0.30.12: apertura y reapertura reales de la macro principal, con perfil
  cargado desde resources/: aprobadas en modo editor, en un home aislado.
- Multifinger nativo: siete comprobaciones aprobadas en viewer. Dos intentos en
  editor terminaron con código 3489660927 sin informe de la macro. **El test
  multifinger en editor no está aprobado en esta revisión**. Su causa permanece
  sin determinar; ya se observaron terminaciones intermitentes antes de esta fase.
  Los resultados anteriores de editor no sustituyen estos intentos fallidos.

Logs y resultados: verification/minimal_root/. No se repitió toda la batería de
253 pruebas ni todas las integraciones PowerShell de la revisión anterior. La
aceptación del ZIP final se registra en validation/release_checks.json.

El ZIP conserva el formato instalable plano de KLayout. El empaquetador proyecta
los recursos y scripts de sus carpetas al formato de distribución y cambia de
forma determinista package-dir de src a . para los módulos planos. La proyección
es idempotente y se comprueba reconstruyendo el ZIP extraído. El repositorio usa
las carpetas organizadas; los archivos planos del ZIP son artefactos generados.
