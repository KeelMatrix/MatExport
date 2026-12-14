[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [string]$RunDirectory,
    [Parameter(Mandatory)]
    [string]$Commit,
    [switch]$WithoutIcon
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$env:KEELMATRIX_NO_TELEMETRY = '1'
$env:DOTNET_CLI_TELEMETRY_OPTOUT = '1'

$root = Split-Path -Parent $PSScriptRoot
$RunDirectory = [IO.Path]::GetFullPath($RunDirectory)
$evaluation = Join-Path $RunDirectory 'metadata.json'
$selection = Join-Path $RunDirectory 'quick-start.json'
$packages = Join-Path $RunDirectory 'packages'
$corpus = Join-Path $RunDirectory 'corpus'
$contract = @($root, $evaluation, $selection, '--archives', $packages, '--commit', $Commit)
if ($WithoutIcon) { $contract += '--without-icon' }
python (Join-Path $PSScriptRoot 'package_contract.py') @contract

$shipping = (Get-Content -Raw -LiteralPath $evaluation | ConvertFrom-Json) | Where-Object IsPackable -EQ true
$example = Get-Content -Raw -LiteralPath $selection | ConvertFrom-Json
$installArguments = [string[]]$example.arguments
$consumerFeed = Join-Path $RunDirectory 'consumer-feed'
New-Item -ItemType Directory $consumerFeed | Out-Null
$id = $shipping.PackageId
$version = $shipping.PackageVersion
dotnet run --file (Join-Path $PSScriptRoot 'VerifySymbols.cs') '--' $packages $id $version $Commit
$packageName = "$id.$version.nupkg"
$candidate = Join-Path $packages $packageName
$expected = (Get-FileHash -Algorithm SHA256 $candidate).Hash
Copy-Item -LiteralPath $candidate -Destination $consumerFeed
$feedPath = [Security.SecurityElement]::Escape($consumerFeed)
$config = Join-Path $RunDirectory 'consumer.NuGet.config'
@"
<configuration>
<packageSources>
    <clear />
    <add key="candidate" value="$feedPath" />
    <add key="nuget.org" value="https://api.nuget.org/v3/index.json" />
</packageSources>
<packageSourceMapping>
    <packageSource key="candidate"><package pattern="$id" /></packageSource>
    <packageSource key="nuget.org"><package pattern="*" /></packageSource>
</packageSourceMapping>
</configuration>
"@ | Set-Content -LiteralPath $config
foreach ($tfm in @('net10.0', 'net11.0')) {
    $consumer = [IO.Directory]::CreateTempSubdirectory("matexport-$tfm-").FullName
    $cache = Join-Path $consumer 'packages'
    $project = Join-Path $consumer 'QuickStart.csproj'
    $program = Join-Path $consumer 'Program.cs'
    Copy-Item -LiteralPath (Join-Path $root 'global.json') -Destination $consumer
    Push-Location $consumer
    try {
        @"
<Project Sdk="Microsoft.NET.Sdk">
<PropertyGroup>
    <OutputType>Exe</OutputType>
    <TargetFramework>$tfm</TargetFramework>
</PropertyGroup>
</Project>
"@ | Set-Content -LiteralPath $project
        [IO.File]::WriteAllText($program, $example.program)
        Write-Host ("dotnet " + ($installArguments -join " ") + " --no-restore")
        dotnet @installArguments --no-restore
        dotnet restore $project --configfile $config --packages $cache --no-http-cache
        $restored = Join-Path $cache "$($id.ToLowerInvariant())/$version/$($packageName.ToLowerInvariant())"
        $installed = (Get-FileHash -Algorithm SHA256 $restored).Hash
        if ($installed -ne $expected) { throw "Consumer restored an unexpected package." }
        Write-Host "Restored $packageName on $tfm with SHA-256 $installed"
        dotnet run --project $project -c Release --no-restore "-p:RestorePackagesPath=$cache"
        python (Join-Path $root 'tests/interop/verify.py') $consumer quickstart
        if ($tfm -eq 'net10.0') {
            Copy-Item -LiteralPath (Join-Path $consumer 'samples.mat') -Destination $corpus
        }
        Copy-Item -LiteralPath (Join-Path $root 'tests/interop/VerifyPublication.cs') -Destination $program
        # Copy-Item can preserve an older timestamp than the quick-start binary.
        dotnet build $project -c Release --no-restore --no-incremental "-p:RestorePackagesPath=$cache"
        dotnet run --project $project -c Release --no-build --no-restore
    }
    finally {
        Pop-Location
        [IO.Directory]::Delete($consumer, $true)
    }
}
