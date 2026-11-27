@echo off
call "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"
"C:\Users\jduro\OneDrive - KU Leuven\2.- Master\1.3 PEC\Project\validation\dev4\tools\openvaf03\openvaf.exe" --version
"C:\Users\jduro\OneDrive - KU Leuven\2.- Master\1.3 PEC\Project\validation\dev4\tools\openvaf03\openvaf.exe" -D__NGSPICE__ --target_cpu generic -o psp103.osdi psp103/psp103.va
"C:\Users\jduro\OneDrive - KU Leuven\2.- Master\1.3 PEC\Project\validation\dev4\tools\openvaf03\openvaf.exe" -D__NGSPICE__ --target_cpu generic -o psp103_nqs.osdi psp103/psp103_nqs.va
