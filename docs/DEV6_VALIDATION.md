# dev6 — verificación de la corrección de instalación

27 pruebas aprobadas en 96.41 s. Incluyen ocho escenarios PowerShell sobre fixtures
temporales y tests de rutas, instalador Python y consistencia del versionado. Las
fixtures reproducen macro legacy sin ownership, paquete Python viejo, modificaciones,
manifiesto ausente/corrupto o vacío de la desinstalación anterior, migración aprobada,
upgrade, perfiles y plugins ajenos, rollback de movimiento y de copia, proceso
KLayout simulado con PID y rechazo de cambios posteriores a la vista previa.
Los nombres de proceso se simulan para un test determinista; no se mata ningún proceso.
Las fixtures guardan y comparan hashes de las rutas activas antes/después; los backups
se conservan y se verifican independientemente. Logs y JUnit: verification/dev6/.

KLayout real 0.30.12, editor, Python embebido 3.11.6: siete comprobaciones aprobadas,
PSP real con diez NMOS, referencia independiente del mismo PSP, cambio de Gate bias,
exportación, original OPEN y reapertura. No se ejecutó el gesto físico Shift.
La corriente nominal fue 0.005333475688024614 A, idéntica al caso de referencia.
Los checkpoints y faulthandler mejoran el diagnóstico; no demuestran que la causa
histórica del cierre 3489660927 esté resuelta. No hubo cambios en el solver.

El parser packaging rechaza 0.4.0.dev5.post1 y acepta 0.4.0.dev6. Se utiliza dev6.
No se repitió toda la batería científica anterior, al no cambiar el motor físico.
La aceptación del ZIP completo, instalación y reconstrucción se registra en
validation/release_checks.json después de ejecutar las comprobaciones.
