[CmdletBinding()]
param(
    [switch]$AllowMissingIcon,
    [switch]$SmallCorpus,
    [ValidateNotNullOrEmpty()]
    [string]$ReleaseTag,
    [string]$OutputDirectory = (Join-Path $PSScriptRoot '../artifacts/validation')
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$env:KEELMATRIX_NO_TELEMETRY = '1'
$env:DOTNET_CLI_TELEMETRY_OPTOUT = '1'
$root = Split-Path -Parent $PSScriptRoot
$timer = [Diagnostics.Stopwatch]::StartNew()
$previousPackages = $env:NUGET_PACKAGES
Push-Location $root
try {
    function Run-Dotnet {
        Write-Host ("dotnet " + ($args -join " "))
        dotnet @args
        if ($LASTEXITCODE -ne 0) { throw "dotnet $($args[0]) failed." }
    }

    function Check-Ignores {
        param([string]$IgnoreFile)
        $probe = Join-Path $run (New-Guid)
        New-Item -ItemType Directory $probe | Out-Null
        git -C $probe init --quiet
        Copy-Item -LiteralPath $IgnoreFile -Destination (Join-Path $probe '.gitignore')
        $ignored = @('.vs/workspace/cache', '.idea/.name', '.vscode/settings.json',
                'src/lib/bin/Release/lib.dll', 'src/lib/obj/project.assets.json',
                'tests/TestResults/results.xml', 'src/lib/project.csproj.user', 'app.suo', 'app.userprefs', 'app.log',
                '.env', '.env.local', 'tests/.env.ci', 'keelmatrix.telemetry.json', 'tests/keelmatrix.telemetry.json',
                'coverage/coverage.xml', 'tests/report.coverage', 'tests/report.coveragexml', 'coverage.cobertura.xml',
                'MatExport.nupkg', 'MatExport.snupkg', 'custom/output/MatExport.nupkg', 'custom/output/MatExport.snupkg',
                'local-feed/feed.index', 'package-feed/feed.index', 'custom/consumer-feed/feed.index',
                'packages/feed.index', 'artifacts/validation/log.txt')
        $visible = @('NuGet.config', 'keelmatrix.website.json', 'global.json',
                'src/KeelMatrix.MatExport/packages.lock.json', 'tests/MatExport.Corpus/packages.lock.json',
                'tests/KeelMatrix.MatExport.Tests/packages.lock.json')
        $PSNativeCommandUseErrorActionPreference = $false
        foreach ($path in $ignored + $visible) {
            git -C $probe -c core.excludesFile= check-ignore --quiet -- $path
            if ($LASTEXITCODE -notin @(0, 1)) { throw "git check-ignore failed for $path." }
            if ($path -in $ignored -and $LASTEXITCODE -ne 0) { throw "Generated path is not ignored: $path" }
            if ($path -in $visible -and $LASTEXITCODE -ne 1) { throw "Repository input is ignored: $path" }
        }
    }

    $commit = (git rev-parse HEAD).Trim()
    $iconPath = Join-Path $root 'icon.png'
    $missingIcon = !(Test-Path -LiteralPath $iconPath -PathType Leaf)
    if (!$missingIcon) {
        git ls-files --error-unmatch -- icon.png | Out-Null
        git diff --quiet HEAD -- icon.png
    }

    $run = Join-Path ([IO.Path]::GetFullPath($OutputDirectory)) (New-Guid)
    New-Item -ItemType Directory -Path $run | Out-Null
    Write-Host "Validating $commit in $run"
    Run-Dotnet --version
    Run-Dotnet --list-runtimes

    $projects = @(([xml](Get-Content -Raw KeelMatrix.MatExport.slnx)).SelectNodes('//Project') |
        ForEach-Object { $_.GetAttribute('Path') })
    $evaluated = foreach ($project in $projects) {
        $query = '-getProperty:IsPackable,PackageId,Version,PackageVersion,TargetFramework,PackageTags,PackageProjectUrl,RepositoryUrl,PackageIcon,PackageReadmeFile,Description,MSBuildProjectFullPath,MSBuildProjectDirectory'
        $result = Run-Dotnet msbuild $project -nologo '-p:Configuration=Release' $query '-getItem:None' |
            Out-String | ConvertFrom-Json
        $packItems = @($result.Items.None | Where-Object Pack -EQ true |
            Select-Object FullPath, Link, Pack, PackagePath)
        $result.Properties | Add-Member -NotePropertyName PackItems -NotePropertyValue $packItems -PassThru
    }
    $packable = @($evaluated | Where-Object IsPackable -EQ true)
    $evaluation = Join-Path $run 'metadata.json'
    ConvertTo-Json -InputObject @($evaluated) -Depth 5 | Set-Content -LiteralPath $evaluation -Encoding utf8
    $selection = Join-Path $run 'quick-start.json'
    $contract = @('build/package_contract.py', $root, $evaluation, $selection)
    $release = $PSBoundParameters.ContainsKey('ReleaseTag')
    if ($release) { $contract += @('--tag', $ReleaseTag) }
    python @contract
    if ($missingIcon -and (!$AllowMissingIcon -or $release)) {
        throw 'The repository-root icon.png is required for this pack.'
    }
    $negativeIgnore = Join-Path $run 'incomplete.gitignore'
    Get-Content .gitignore | Where-Object { $_ -ne '.vs/' } | Set-Content $negativeIgnore
    $rejected = $false
    try {
        Check-Ignores $negativeIgnore
    }
    catch {
        if ($_.Exception.Message -ne 'Generated path is not ignored: .vs/workspace/cache') { throw }
        $rejected = $true
    }
    if (!$rejected) { throw 'The ignore check accepted the negative control.' }
    Check-Ignores .gitignore

    python -m unittest discover -s build -p test_package_contract.py

    Run-Dotnet clean -c Release --nologo -v quiet
    $env:NUGET_PACKAGES = Join-Path $run 'restore-cache'
    Run-Dotnet restore --locked-mode --no-http-cache --configfile NuGet.config
    Run-Dotnet format whitespace --verify-no-changes --no-restore
    Run-Dotnet build -c Release --no-restore --nologo
    Run-Dotnet test -c Release --no-build '--' RunConfiguration.TreatNoTestsAsError=true
    $corpus = Join-Path $run 'corpus'
    $scope = if ($SmallCorpus) { 'small' } else { 'full' }
    Run-Dotnet run --project tests/MatExport.Corpus -c Release --no-build '--' $corpus $scope
    python tests/interop/verify.py $corpus $scope

    $packages = Join-Path $run 'packages'
    Run-Dotnet pack $packable[0].MSBuildProjectFullPath -c Release --no-build -o $packages "-p:WithoutPackageIcon=$missingIcon"
    & (Join-Path $PSScriptRoot 'TestPackage.ps1') -RunDirectory $run -Commit $commit -WithoutIcon:$missingIcon
    if ($missingIcon) { Write-Host 'Diagnostic package: icon metadata, entry, and hash checks require the committed icon.' }
    Write-Host "Validation passed for $commit in $([math]::Round($timer.Elapsed.TotalSeconds, 1)) seconds. Output: $run"
}
finally {
    $env:NUGET_PACKAGES = $previousPackages
    Pop-Location
}
