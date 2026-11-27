# Reviewed local releases only. Content hashes verify integrity, not authorship.
param([string]$Project=$PSScriptRoot,[string]$Destination='')
$ErrorActionPreference='Stop'
if ($Project -eq $PSScriptRoot -and !(Test-Path -LiteralPath (Join-Path $PSScriptRoot 'release-manifest.json')) -and (Split-Path $PSScriptRoot -Leaf) -eq 'install' -and (Test-Path -LiteralPath (Join-Path $PSScriptRoot '../../pyproject.toml'))) { $Project=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..')) }
Add-Type -AssemblyName System.IO.Compression.FileSystem
if (!$Destination) { $Destination=$env:KLAYOUT_HOME }
if (!$Destination) { $Destination=Join-Path $env:USERPROFILE 'KLayout' }
while ($true) {
    Write-Host "`nPEoC - $Destination`n1 Install release from dist`n2 Preview uninstall`n3 Uninstall owned files with backup`n4 Change destination`n5 Migrate legacy PEoC installation (with backup)`n0 Exit"
    switch (Read-Host 'Option') {
        '0' { return }
        '4' { $Destination=Read-Host 'Absolute KLayout user configuration path' }
        {$_ -in '2','3'} {
            $apply=$_ -eq '3'
            & (Join-Path $PSScriptRoot 'install_windows.ps1') -Destination $Destination -Uninstall -DryRun
            if ($apply -and (Read-Host 'Apply? [Y/N]') -eq 'Y') { & (Join-Path $PSScriptRoot 'install_windows.ps1') -Destination $Destination -Uninstall }
        }
        {$_ -in '1','5'} {
            $migration=$_ -eq '5'
            $stage=$null;$planPath=$null
            try {
                $releases=@(Get-ChildItem -LiteralPath (Join-Path $Project 'dist') -File -Filter '*.zip' | Sort-Object Name -Descending)
                for ($i=0;$i -lt $releases.Count;$i++) { Write-Host "$($i+1) $($releases[$i].Name)" }
                $n=0
                if (![int]::TryParse((Read-Host 'Number; 0 cancels'),[ref]$n) -or $n -lt 0 -or $n -gt $releases.Count) { throw 'Invalid release' }
                if (!$n) { break }
                $release=$releases[$n-1]
                $sha=[Security.Cryptography.SHA256]::Create()
                try { $hash=([BitConverter]::ToString($sha.ComputeHash([IO.File]::ReadAllBytes($release.FullName)))).Replace('-','').ToLowerInvariant() }
                finally { $sha.Dispose() }
                Write-Host "Archive SHA256: $hash"
                $stage=Join-Path ([IO.Path]::GetTempPath()) ('peoc-verified-'+[guid]::NewGuid().ToString('N'))
                $zip=[IO.Compression.ZipFile]::OpenRead($release.FullName)
                try {
                    foreach ($entry in $zip.Entries) {
                        $name=$entry.FullName
                        if ([IO.Path]::IsPathRooted($name) -or $name.Contains(':') -or ($name -split '[/\\]') -contains '..') { throw 'Unsafe ZIP path' }
                    }
                } finally { $zip.Dispose() }
                [IO.Compression.ZipFile]::ExtractToDirectory($release.FullName,$stage)
                # Run our canonical installer, never arbitrary code from the ZIP.
                $installer=Join-Path $PSScriptRoot 'install_windows.ps1'
                if ($migration) {
                    $planPath=$stage+'.migration.json'
                    $options=@{MigrationPlanPath=$planPath;IncludeModified=((Read-Host 'Include registered modified files in backup? [Y/N]') -eq 'Y')}
                    & $installer -Source $stage -Destination $Destination -MigrateLegacy -DryRun @options
                    if ((Read-Host 'Move ONLY selected files shown with hashes to backup and install? [Y/N]') -eq 'Y') { & $installer -Source $stage -Destination $Destination -MigrateLegacy -ApproveMigration @options }
                    break
                }
                & $installer -Source $stage -Destination $Destination -DryRun
                if ((Read-Host 'Install reviewed local release? [Y/N]') -eq 'Y') {
                    & $installer -Source $stage -Destination $Destination -ReleaseArchive $release.FullName -ReleaseArchiveSha256 $hash
                }
            } catch { Write-Host "ERROR: $_" -ForegroundColor Red }
            finally {
                if ($stage -and (Test-Path -LiteralPath $stage)) {
                    $tempRoot=[IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\')
                    $full=[IO.Path]::GetFullPath($stage)
                    if (!$full.StartsWith($tempRoot+'\peoc-verified-',[StringComparison]::OrdinalIgnoreCase)) { throw 'Refusing unsafe staging cleanup' }
                    if ($planPath -and [IO.Path]::GetFullPath($planPath) -eq ($full+'.migration.json') -and (Test-Path -LiteralPath $planPath)) { Remove-Item -LiteralPath $planPath -Force }
                    Remove-Item -LiteralPath $full -Recurse -Force
                }
            }
        }
    }
}
