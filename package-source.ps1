$ErrorActionPreference = 'Stop'
$taskRoot = $PSScriptRoot
$taskRelease = Join-Path $taskRoot 'artifacts\release'
$taskStage = [System.IO.Path]::GetFullPath((Join-Path $taskRoot 'artifacts\public-source'))
if (-not $taskStage.StartsWith($taskRoot + [System.IO.Path]::DirectorySeparatorChar, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw 'Stage path must stay inside this workspace.'
}
if (Test-Path -LiteralPath $taskStage) { Remove-Item -LiteralPath $taskStage -Recurse -Force }
New-Item -ItemType Directory -Path $taskStage -Force | Out-Null
# Package exactly what git tracks, so a new module can never be left out of the source zip.
$taskFiles = @(git -C $taskRoot ls-files)
if ($LASTEXITCODE -ne 0 -or $taskFiles.Count -eq 0) { throw 'git ls-files failed; run this from the repository.' }
foreach ($taskRelative in $taskFiles) {
    $taskSource = Join-Path $taskRoot $taskRelative
    if (-not (Test-Path -LiteralPath $taskSource)) { throw "Missing source file: $taskRelative" }
    $taskDestination = Join-Path $taskStage $taskRelative
    New-Item -ItemType Directory -Path (Split-Path -Parent $taskDestination) -Force | Out-Null
    Copy-Item -LiteralPath $taskSource -Destination $taskDestination
}
New-Item -ItemType Directory -Path $taskRelease -Force | Out-Null
$taskVersion = [regex]::Match((Get-Content -Raw -LiteralPath (Join-Path $taskRoot 'version.py')), 'VERSION = "([^"]+)"').Groups[1].Value
if (-not $taskVersion) { throw 'version.py has no VERSION.' }
$taskZip = Join-Path $taskRelease "LimitsHalo-$taskVersion-source.zip"
if (Test-Path -LiteralPath $taskZip) { Remove-Item -LiteralPath $taskZip -Force }
Compress-Archive -Path (Join-Path $taskStage '*') -DestinationPath $taskZip -CompressionLevel Optimal
Write-Output $taskZip
