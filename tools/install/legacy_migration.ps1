# Explicit, hash-selected migration. Never infer ownership from a filename.
function Get-LegacyPlan {
    param([string]$HomePath,[switch]$IncludeModified)
    $catalogPath=Join-Path $PSScriptRoot 'legacy-hashes.json'
    $catalog=Get-Content -LiteralPath $catalogPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $known=@{};foreach($h in $catalog.hashes){$known[$h]=$true}
    $owned=@{};$state='ABSENT';$installed='UNKNOWN';$manifest=Safe $HomePath 'peoc-install-manifest.json'
    if(Test-Path -LiteralPath $manifest){
        try {
            $doc=Get-Content -LiteralPath $manifest -Raw -Encoding UTF8 | ConvertFrom-Json
            if(!$doc.files -or !$doc.version){throw 'Invalid ownership schema'}
            foreach($e in $doc.files.PSObject.Properties){$null=Safe $HomePath $e.Name;if($e.Value -notmatch '^[0-9a-fA-F]{64}$'){throw 'Invalid hash'};$owned[$e.Name]=$e.Value}
            $state='REGISTERED';$installed=$doc.version
        } catch {$owned=@{};$state='CORRUPT'}
    }
    $entries=@()
    foreach($sub in @('pymacros','macros','python')){
        $folder=Safe $HomePath $sub
        if(!(Test-Path -LiteralPath $folder)){continue}
        foreach($file in Get-ChildItem -LiteralPath $folder -Recurse -File -Force){
            $name=$file.FullName.Substring($HomePath.Length+1).Replace('\','/');$null=Safe $HomePath $name
            $hash=Hash $file.FullName;$class='FOREIGN_OR_UNKNOWN';$select=$false
            $profile=($name -match '(^|/)peoc_profiles/' -or ($name -match '(^|/)profiles/' -and $name -notmatch '\.(py|pyc|pyo)$')) -or $name.EndsWith('peoc_gf180_default.json')
            if($profile){$class='PRESERVED_PROFILE'}
            elseif($owned.ContainsKey($name)){
                if($owned[$name] -eq $hash){$class='REGISTERED_UNMODIFIED';$select=$true}
                else {$class='REGISTERED_MODIFIED';$select=[bool]$IncludeModified}
            } elseif($known.ContainsKey($hash)){$class='KNOWN_LEGACY_HASH';$select=$true}
            $entries+=@{path=$name;bytes=$file.Length;sha256=$hash;classification=$class;selected=$select}
        }
    }
    if($state -eq 'CORRUPT'){$f=Get-Item -LiteralPath $manifest;$entries+=@{path='peoc-install-manifest.json';bytes=$f.Length;sha256=(Hash $manifest);classification='CORRUPT_MANIFEST';selected=$true}}
    return @{schema=1;destination=$HomePath;installed_release=$installed;manifest_state=$state;entries=$entries}
}
function Invoke-LegacyMigration {
    param([string]$HomePath,[string]$ReleaseSource,[switch]$IncludeModified,[switch]$Approved,[switch]$Preview,[int]$FailAfter=0,[string]$PlanPath='')
    $plan=Get-LegacyPlan $HomePath -IncludeModified:$IncludeModified
    $plan.processes=@(Get-Process -Name 'klayout','klayout_app' -ErrorAction SilentlyContinue | ForEach-Object {@{name=$_.ProcessName;pid=$_.Id}})
    $plan | ConvertTo-Json -Depth 12 | Write-Host
    if($Preview){if($PlanPath){$plan | ConvertTo-Json -Depth 15 | Set-Content -LiteralPath $PlanPath -Encoding UTF8};return}
    if(!$Approved){throw 'BLOCKED: explicit -ApproveMigration confirmation required after reviewing preview'}
    if($PlanPath){
        $approvedPlan=Get-Content -LiteralPath $PlanPath -Raw -Encoding UTF8 | ConvertFrom-Json
        if($approvedPlan.destination -ne $HomePath){throw 'BLOCKED: preview destination changed'}
        $approvedEntries=@($approvedPlan.entries | Where-Object {$_.selected});$current=@{}
        if ($approvedEntries.Count -ne @($plan.entries | Where-Object {$_.selected}).Count) { throw 'BLOCKED: selection changed since preview' }
        foreach($e in $plan.entries){$current[$e.path]=$e}
        foreach($e in $approvedEntries){
            $null=Safe $HomePath $e.path
            if(!$current.ContainsKey($e.path) -or !$current[$e.path].selected -or $current[$e.path].sha256 -ne $e.sha256 -or $current[$e.path].bytes -ne $e.bytes){throw 'BLOCKED: selected files changed since preview'}
        }
        foreach($e in $plan.entries){$e.selected=$false}
        foreach($e in $approvedEntries){$current[$e.path].selected=$true}
    }
    $processes=@(Get-Process -Name 'klayout','klayout_app' -ErrorAction SilentlyContinue)
    if($processes.Count){throw ('BLOCKED: Close KLayout first. '+(($processes | ForEach-Object {"$($_.ProcessName) PID=$($_.Id)"}) -join ', '))}
    $base=Join-Path (Split-Path $HomePath -Parent) 'PEoC-migration-backups'
    $backup=Safe $base ([guid]::NewGuid().ToString('N'));$null=Safe $backup 'migration.json'
    New-Item -ItemType Directory -Path $backup -Force | Out-Null
    $selected=@($plan.entries | Where-Object {$_.selected});$moved=@();$plan.backup=$backup;$plan.status='PREPARED'
    foreach($e in $selected){$e.source=Safe $HomePath $e.path;$e.target=Safe $backup $e.path}
    $record=Join-Path $backup 'migration.json'
    $plan | ConvertTo-Json -Depth 15 | Set-Content -LiteralPath $record -Encoding UTF8
    try {
        foreach($e in $selected){
            if((Hash $e.source) -ne $e.sha256 -or (Get-Item -LiteralPath $e.source).Length -ne $e.bytes){throw 'Migration source changed after preview'}
            New-Item -ItemType Directory -Path (Split-Path $e.target -Parent) -Force | Out-Null
            Move-Item -LiteralPath $e.source -Destination $e.target;$moved+=$e
            if((Hash $e.target) -ne $e.sha256){throw 'Migration backup hash mismatch'}
            if($FailAfter -gt 0 -and $moved.Count -eq $FailAfter){throw 'Injected migration failure'}
        }
        $plan.status='BACKUP_VERIFIED';$plan | ConvertTo-Json -Depth 15 | Set-Content -LiteralPath $record -Encoding UTF8
        # Child invocation retains strict release and ownership checks and its own rollback.
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'install_windows.ps1') -Source $ReleaseSource -Destination $HomePath
        if($LASTEXITCODE -ne 0){throw "Installation failed ($LASTEXITCODE)"}
        $plan.status='COMPLETED'
    } catch {
        $reason=$_;[array]::Reverse($moved)
        foreach($e in $moved){
            if(Test-Path -LiteralPath $e.source){throw "BLOCKED rollback conflict: $($e.source). Backup: $backup; $reason"}
            Move-Item -LiteralPath $e.target -Destination $e.source
            if((Hash $e.source) -ne $e.sha256){throw 'Rollback hash mismatch'}
        }
        $plan.status='ROLLED_BACK';$plan | ConvertTo-Json -Depth 15 | Set-Content -LiteralPath $record -Encoding UTF8
        throw "Migration rolled back; backup: $backup; $reason"
    }
    $plan | ConvertTo-Json -Depth 15 | Set-Content -LiteralPath $record -Encoding UTF8
    Write-Host "COMPLETED migration and installation; backup: $backup"
}
