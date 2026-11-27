# Manifest-owned deployment for Windows PowerShell 5.1. No Python required.
param([string]$Source=$PSScriptRoot,[string]$Destination='',
      [switch]$Uninstall,[switch]$DryRun,[switch]$MigrateLegacy,[switch]$ApproveMigration,[switch]$IncludeModified,[int]$MigrationFailAfter=0,[string]$MigrationPlanPath='',[string]$ReleaseArchive='',[string]$ReleaseArchiveSha256='')
$ErrorActionPreference='Stop'
if ($Source -eq $PSScriptRoot -and !(Test-Path -LiteralPath (Join-Path $PSScriptRoot 'release-manifest.json')) -and (Split-Path $PSScriptRoot -Leaf) -eq 'install' -and (Test-Path -LiteralPath (Join-Path $PSScriptRoot '../../pyproject.toml'))) { $Source=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../..')) }
function Safe([string]$base,[string]$name) {
    $root=[IO.Path]::GetFullPath($base).TrimEnd('\')
    if ([IO.Path]::IsPathRooted($name) -or $name.Contains(':') -or ($name -split '[/\\]') -contains '..') { throw "Unsafe path: $name" }
    $full=[IO.Path]::GetFullPath((Join-Path $root $name))
    if (!$full.StartsWith($root+'\',[StringComparison]::OrdinalIgnoreCase)) { throw 'Path escapes destination' }
    $p=$full
    while ($p) {
        if (Test-Path -LiteralPath $p) {
            if ((Get-Item -LiteralPath $p -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Linked path refused: $p" }
        }
        $next=[IO.Path]::GetDirectoryName($p);if ($next -eq $p) { break };$p=$next
    }
    return $full
}
function Hash([string]$p) {
    $sha=[Security.Cryptography.SHA256]::Create()
    try { return ([BitConverter]::ToString($sha.ComputeHash([IO.File]::ReadAllBytes($p)))).Replace('-','').ToLowerInvariant() }
    finally { $sha.Dispose() }
}
function Is-Ephemeral([string]$name) {
    # Mirrors release_artifacts.is_ephemeral; hashes of declared files are never skipped.
    $parts=$name -split '/';$leaf=$parts[-1]
    if ($leaf -match '\.(py|pyw|lym|ps1|bat|cmd|rb|dll|pyd|so)$') { return $false }
    if ($leaf -ceq '.DS_Store') { return $true }
    if ($parts -ccontains '__pycache__' -and $leaf -cmatch '\.(pyc|pyo)$') { return $true }
    $index=[array]::IndexOf($parts,'.pytest_cache')
    if ($index -ge 0) {
        $suffix=($parts[($index+1)..($parts.Length-1)] -join '/')
        return $suffix -cin @('.gitignore','CACHEDIR.TAG','README.md','v/cache/nodeids','v/cache/lastfailed','v/cache/stepwise','v/cache/durations')
    }
    if ($parts.Length -eq 1 -and !$leaf.EndsWith('.json') -and $leaf -cmatch '^\.coverage(?:\.[A-Za-z0-9_-]+\.[0-9]+\.[A-Za-z0-9_-]+)?$') { return $true }
    if ($parts -ccontains '.mypy_cache' -or $parts -ccontains '.ruff_cache') {
        return $leaf -cin @('.gitignore','CACHEDIR.TAG') -or $leaf -cmatch '(\.data\.json|\.meta\.json|\.db|\.db-journal|\.db-wal|\.db-shm)$|^[0-9]+$'
    }
    if ($parts[0] -ceq '.tox') {
        return $leaf -cin @('.gitignore','CACHEDIR.TAG') -or ($parts.Length -gt 2 -and $parts -ccontains 'log' -and $leaf.EndsWith('.log'))
    }
    return $false
}
. (Join-Path $PSScriptRoot 'legacy_migration.ps1')
try {
    if (!$Destination) { $Destination=$env:KLAYOUT_HOME }
    if (!$Destination) { $Destination=Join-Path $env:USERPROFILE 'KLayout' }
    $Destination=[IO.Path]::GetFullPath($Destination).TrimEnd('\')
    if ($Destination -eq [IO.Path]::GetPathRoot($Destination).TrimEnd('\') -or (Test-Path -LiteralPath (Join-Path $Destination 'klayout_app.exe'))) { throw 'Select the user configuration directory, not the application or drive root.' }
    $null=Safe $Destination 'python'
    if ($MigrateLegacy) { Invoke-LegacyMigration $Destination $Source -Preview:$DryRun -Approved:$ApproveMigration -IncludeModified:$IncludeModified -FailAfter $MigrationFailAfter -PlanPath $MigrationPlanPath; return }
    $running=@(Get-Process -Name 'klayout','klayout_app' -ErrorAction SilentlyContinue)
    if ($running.Count -and !$DryRun) { throw ('BLOCKED: Close KLayout first. '+(($running | ForEach-Object {"$($_.ProcessName) PID=$($_.Id)"}) -join ', ')) }
    if ($running.Count) { Write-Host ('BLOCKED by running KLayout: '+(($running | ForEach-Object {"$($_.ProcessName) PID=$($_.Id)"}) -join ', ')) }
    foreach ($name in @('klayout-power-switch-extractor','PEoC_Layout_Toolkit')) {
        if (Test-Path -LiteralPath (Safe $Destination ('salt/'+$name))) { throw 'Disable the duplicate known Salt installation first.' }
    }
    $files=@{};$version=$null;$releaseHash=$null
    if (!$Uninstall) {
        $releasePath=Safe $Source 'release-manifest.json'
        if (!(Test-Path -LiteralPath $releasePath)) { throw 'Missing release manifest. Build/extract a verified consolidated release first.' }
        $release=Get-Content -LiteralPath $releasePath -Raw -Encoding UTF8 | ConvertFrom-Json
        $version=$release.version;$releaseHash=Hash $releasePath
        $declared=@{}
        foreach ($entry in $release.files.PSObject.Properties) {
            $p=Safe $Source $entry.Name
            if (!(Test-Path -LiteralPath $p -PathType Leaf) -or (Hash $p) -ne $entry.Value) { throw "Release hash mismatch: $($entry.Name)" }
            $declared[$entry.Name]=$true
            $name=$entry.Name
            if ($name -eq 'PEoC_Layout_Toolkit.lym') { $files['pymacros/'+$name]=$p }
            elseif ($name -match '^klayout_power_switch_extractor/.+\.(py|json)$' -or $name -match '^peoc_toolkit_[A-Za-z0-9_]+\.py$' -or $name -match '^peoc_profiles/[^/]+\.json$' -or $name -eq 'peoc_gf180_default.json') { $files['python/'+$name]=$p }
        }
        # Extra pytest/bytecode metadata may exist after tests; extra release code may not.
        foreach ($file in Get-ChildItem -LiteralPath $Source -Recurse -File -Force) {
            $name=$file.FullName.Substring([IO.Path]::GetFullPath($Source).TrimEnd('\').Length+1).Replace('\','/')
            $null=Safe $Source $name
            if ($name -ceq 'release-manifest.json' -or $declared.ContainsKey($name)) { continue }
            if (!(Is-Ephemeral $name)) { throw "Release file set mismatch: unexpected $name" }
        }
        foreach ($required in @('python/klayout_power_switch_extractor/__init__.py','python/peoc_toolkit_app.py','pymacros/PEoC_Layout_Toolkit.lym')) {
            if (!$files.ContainsKey($required)) { throw "Incomplete release: $required" }
        }
    }
    $manifest=Safe $Destination 'peoc-install-manifest.json'
    $old=@{}
    if (Test-Path -LiteralPath $manifest) {
        try { $doc=Get-Content -LiteralPath $manifest -Raw -Encoding UTF8 | ConvertFrom-Json
            if (!$doc.files -or !$doc.version) { throw 'Invalid manifest schema' }
            foreach ($e in $doc.files.PSObject.Properties) { $null=Safe $Destination $e.Name;if($e.Value -notmatch '^[0-9a-fA-F]{64}$'){throw 'Invalid ownership hash'} }
        } catch { throw 'BLOCKED: corrupt/partial ownership manifest. Review explicit legacy migration.' }
        if ($Uninstall) { $version=$doc.version }
        foreach ($entry in $doc.files.PSObject.Properties) { $old[$entry.Name]=$entry.Value }
    }
    $inventory=Get-LegacyPlan $Destination
    $blockers=@($inventory.entries | Where-Object { !$old.ContainsKey($_.path) -and $_.classification -ne 'PRESERVED_PROFILE' -and ($_.path -match '(^|/)(PEoC_Layout_Toolkit|klayout_power_switch_extractor)\.lym$|^python/peoc_toolkit_|^python/klayout_power_switch_extractor/') } | ForEach-Object {$_.path})
    if ($Uninstall -and !$old.Count) {
        $state=if($blockers.Count){'BLOCKED'}else{'COMPLETED'}
        $detected=if($version){$version}else{'UNKNOWN'}
        Write-Host "Release: $detected; ownership verified: 0; removed: 0; preserved: $($inventory.entries.Count); blockers: $($blockers -join ', '); backup: none; status: $state"
        Write-Host 'No registered release; only verifiable ownership can be managed. Use migration preview for legacy components.'
        return
    }
    foreach ($sub in @('pymacros','macros')) {
        if ($sub -eq 'macros') {
            $duplicate=$sub+'/PEoC_Layout_Toolkit.lym'
            if ((Test-Path -LiteralPath (Safe $Destination $duplicate)) -and !$old.ContainsKey($duplicate) -and !$Uninstall) { throw "Unmanaged legacy launcher: $duplicate. Migrate explicitly before installation." }
        }
        $legacy=$sub+'/klayout_power_switch_extractor.lym'
        if ((Test-Path -LiteralPath (Safe $Destination $legacy)) -and !$old.ContainsKey($legacy) -and !$Uninstall) { throw "Unmanaged legacy launcher: $legacy. Migrate explicitly before installation." }
    }
    $archive=@{};$preserved=@();$modified=@()
    foreach ($name in $old.Keys) {
        $p=Safe $Destination $name
        if ((Test-Path -LiteralPath $p) -and (($name -match '(^|/)peoc_profiles/' -or ($name -match '(^|/)profiles/' -and $name -notmatch '\.(py|pyc|pyo)$')) -or $name.EndsWith('peoc_gf180_default.json'))) { $preserved+=$name;continue }
        if ((Test-Path -LiteralPath $p -PathType Leaf) -and (Hash $p) -eq $old[$name]) { $archive[$name]=$p }
        else { $modified+=$name }
    }
    foreach ($name in @($files.Keys)) {
        $target=Safe $Destination $name
        if ((Test-Path -LiteralPath $target) -and !$archive.ContainsKey($name)) {
            if (($name -match '(^|/)peoc_profiles/' -or ($name -match '(^|/)profiles/' -and $name -notmatch '\.(py|pyc|pyo)$')) -or $name.EndsWith('peoc_gf180_default.json')) { $preserved+=$name;$files.Remove($name);continue }
            if ((Hash $target) -ne (Hash $files[$name])) { throw "Unowned or modified file: $target. Migrate/archive explicitly first." }
        }
    }
    $preserved=@($preserved | Sort-Object -Unique)
    Write-Host "Destination: $Destination; release: $version"
    foreach ($name in $archive.Keys) { Write-Host "Archive: $name" }
    foreach ($name in $files.Keys) { Write-Host "Install: $name" }
    foreach ($name in $preserved) { Write-Host "Preserve user profile: $name" }
    foreach ($name in $modified) { Write-Host "Preserve modified/missing owned file: $name" }
    if ($DryRun) { return }
    $backup=Safe $Destination ('_peoc_backups/'+[guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $backup -Force | Out-Null
    $saved=@();$written=@()
    function ArchiveFile([string]$name) {
        $a=Safe $Destination $name;$b=Safe $backup $name
        New-Item -ItemType Directory -Path (Split-Path -Parent $b) -Force | Out-Null
        Move-Item -LiteralPath $a -Destination $b
    }
    try {
        foreach ($name in $archive.Keys) { ArchiveFile $name;$saved+=$name }
        if (Test-Path -LiteralPath $manifest) { ArchiveFile 'peoc-install-manifest.json';$saved+='peoc-install-manifest.json' }
        $owned=@{}
        foreach ($name in $files.Keys) {
            $target=Safe $Destination $name
            New-Item -ItemType Directory -Path (Split-Path -Parent $target) -Force | Out-Null
            if (Test-Path -LiteralPath $target) { ArchiveFile $name;$saved+=$name }
            $written+=$name;Copy-Item -LiteralPath $files[$name] -Destination $target
            if ((Hash $target) -ne (Hash $files[$name])) { throw "Copy verification failed: $name" }
            $owned[$name]=Hash $target
        }
        if ($Uninstall) { foreach ($name in $modified) { $owned[$name]=$old[$name] } }
        $record=@{schema=1;version=$version;source=$Source;release_manifest_sha256=$releaseHash;release_archive=$ReleaseArchive;release_archive_sha256=$ReleaseArchiveSha256;files=$owned;preserved_profiles=$preserved;modified=$modified}
        $record.status=if($Uninstall -and ($modified.Count -or $blockers.Count)){'PARTIAL'}else{'COMPLETED'}
        $record.archived=@($archive.Keys);$record.blockers=$blockers;$record.backup=$backup
        $json=$record | ConvertTo-Json -Depth 30
        [IO.File]::WriteAllText($manifest,$json,(New-Object Text.UTF8Encoding($false)))
        [IO.File]::WriteAllText((Join-Path $backup 'operation.json'),$json,(New-Object Text.UTF8Encoding($false)))
        $state=if($Uninstall -and ($modified.Count -or $blockers.Count)){'PARTIAL'}else{'COMPLETED'}
        Write-Host "Release: $version; removed/archived: $($archive.Count); preserved: $($preserved.Count+$modified.Count); blockers: $($blockers -join ', '); status: $state; backup: $backup"
        Write-Host "OK; recoverable backup: $backup"
    } catch {
        $reason=$_
        foreach ($name in @($written)+@('peoc-install-manifest.json')) {
            $target=Safe $Destination $name
            if (Test-Path -LiteralPath $target) {
                $failed=Safe $backup ('failed/'+$name)
                New-Item -ItemType Directory -Path (Split-Path -Parent $failed) -Force | Out-Null
                Move-Item -LiteralPath $target -Destination $failed
            }
        }
        [array]::Reverse($saved)
        foreach ($name in $saved) { Move-Item -LiteralPath (Safe $backup $name) -Destination (Safe $Destination $name) }
        throw "Deployment failed; rollback attempted. Backup: $backup; $reason"
    }
} catch { throw }
