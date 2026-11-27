# dev6 — instalación y migración segura

La corrección usa 0.4.0.dev6: PEP 440 no permite añadir .post1 después de .dev5.
No se ha ejecutado ninguna limpieza sobre la instalación real del usuario.

## Causa de los errores

El instalador solo puede retirar archivos registrados cuyo SHA-256 coincide con
el manifiesto. Una macro antigua sin manifiesto no tiene ownership, aunque su nombre
sea PEoC_Layout_Toolkit.lym. Si difiere del contenido nuevo se rechaza con
`Unowned or modified file`; el rechazo protege las modificaciones personales.
La desinstalación anterior inicializaba la versión a null y solo recorría archivos
registrados: podía escribir un manifiesto vacío e informar OK sin retirar esa macro.
Ahora informa release detectada o UNKNOWN, archivos archivados/preservados, bloqueos,
backup y COMPLETED/PARTIAL/BLOCKED. Un manifiesto corrupto bloquea la instalación
normal y se puede respaldar mediante la migración explícita.

## Procedimiento para tu instalación actual

1. Cierra KLayout voluntariamente. El gestor nunca mata procesos. Si hay uno activo
   se muestra nombre y PID y se bloquean las modificaciones; puedes ver una preview.
2. Ejecuta `tools/install/gestor_peoc.bat`. En opción 4 selecciona el directorio de
   configuración de KLayout que realmente utilizas (KLAYOUT_HOME), no la carpeta del exe.
3. Elige opción 5, selecciona el ZIP dev6. Si tienes archivos registrados modificados,
   decide si quieres incluirlos en el backup. La opción por defecto los conserva.
4. Revisa la vista previa completa: ruta, tamaño, SHA-256, clasificación y selected.
   Solo los hashes del catálogo o el ownership verificable se reconocen como PEoC.
   Los nombres por sí solos no autorizan ningún traslado. Los perfiles quedan excluidos.
5. Confirma Y únicamente tras revisar la selección. Se mueve y verifica el backup
   antes de invocar la instalación con las comprobaciones SHA-256 habituales.

El backup está en `PEoC-migration-backups/<UUID>`, junto al directorio de configuración,
fuera de sus rutas de carga. `migration.json` contiene origen, destino, tamaño, hash,
clasificación y estado. Los componentes ajenos y desconocidos permanecen intactos.
Un componente desconocido que ocupa una ruta necesaria bloquea la instalación:
revísalo y respáldalo manualmente; no se convierte en propio por su nombre.

La migración revierte los traslados si falla una verificación o la instalación.
El instalador tiene además su propio rollback y guarda sus operaciones en
`<home>/_peoc_backups`, fuera de python/macros/pymacros. No se borran históricos.

## CLI y recuperación

Desde el repositorio, con un ZIP previamente extraído y verificado:

```powershell
& .\tools\install\install_windows.ps1 -Source C:\PEoC-test\release -Destination C:\PEoC-test\home -MigrateLegacy -DryRun
& .\tools\install\install_windows.ps1 -Source C:\PEoC-test\release -Destination C:\PEoC-test\home -MigrateLegacy -ApproveMigration
```

`-IncludeModified` permite trasladar al backup modificaciones registradas; requiere
la misma aprobación explícita. Ninguna opción habilita sobrescritura de desconocidos.
Para recuperar tras una migración completada, primero desinstala la release nueva
con ownership verificable. Abre migration.json, verifica los SHA-256 de los archivos
selected en target y restaura cada uno a source solo si esa ruta está libre. Conserva
los backups y sus manifests. Si una ruta contiene cambios posteriores, no la sobrescribas:
compárala manualmente. El antiguo ownership también se conserva en el backup del instalador.

El catálogo legacy-hashes.json registra hashes exactos procedentes de dos ZIPs
identificados por SHA-256: dev5 consolidado y el original v0.3.3 aportado. No se
incluye ni se ejecuta código antiguo como sustituto del código actual.

## Alcance de la validación nativa

Se añadieron checkpoints persistentes y faulthandler al test, sin cambiar el solver.
La ejecución editor dev6 completó las siete comprobaciones, incluyendo PSP real,
referencia independiente con el mismo PSP, Gate bias, original OPEN y reapertura.
Las terminaciones históricas 3489660927 no proporcionaron excepción Python ni
residuales de solver suficientes para atribuir la causa a PSP, Qt o al host. El
éxito actual no demuestra que la intermitencia esté corregida. Un timeout o proceso
terminado sigue siendo fallo, nunca una validación satisfactoria.
