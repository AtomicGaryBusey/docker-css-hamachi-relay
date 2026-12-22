#requires -Version 7.2
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
Set-Location -LiteralPath $PSScriptRoot
[Console]::Title = 'CS:S Hamachi relay - network password'
$networkId = docker compose exec -T relay printenv HAMACHI_NETWORK_ID
if ($LASTEXITCODE -ne 0 -or -not $networkId) {
    throw 'Cannot read the running relay configuration. Start it with docker compose up -d first.'
}
$networkId = $networkId.Trim()
Write-Host "Join Hamachi network $networkId as CSS Local Relay."
Write-Host 'Enter the network password here. It will not be saved.'
$networkPassword = Read-Host 'Hamachi network password' -AsSecureString
$passwordPointer = [IntPtr]::Zero
$joinProcess = $null
try {
    $passwordPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($networkPassword)
    $plainPassword = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($passwordPointer)
    $startInfo = [Diagnostics.ProcessStartInfo]::new()
    $startInfo.FileName = (Get-Command docker.exe).Source
    $startInfo.WorkingDirectory = $PSScriptRoot
    $startInfo.UseShellExecute = $false
    $startInfo.CreateNoWindow = $true
    $startInfo.RedirectStandardInput = $true
    $startInfo.RedirectStandardOutput = $true
    $startInfo.RedirectStandardError = $true
    foreach ($argument in @('compose','exec','-T','relay','python3','/app/join_network.py')) {
        $startInfo.ArgumentList.Add($argument)
    }
    $joinProcess = [Diagnostics.Process]::new()
    $joinProcess.StartInfo = $startInfo
    [void]$joinProcess.Start()
    $outputTask = $joinProcess.StandardOutput.ReadToEndAsync()
    $errorTask = $joinProcess.StandardError.ReadToEndAsync()
    $joinProcess.StandardInput.WriteLine($plainPassword)
    $joinProcess.StandardInput.Close()
    $plainPassword = $null
    if (-not $joinProcess.WaitForExit(60000)) {
        $joinProcess.Kill($true)
        throw 'The network join did not finish within one minute.'
    }
    $resultText = $outputTask.GetAwaiter().GetResult()
    $errorText = $errorTask.GetAwaiter().GetResult()
    if ($resultText.Trim()) {
        $resultText | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'join-result.json') -Encoding utf8
        $joinResult = $resultText | ConvertFrom-Json
        Write-Host $joinResult.message
        if ($joinResult.success) {
            Write-Host 'The network owner may now need to approve CSS Local Relay.'
        }
    }
    if ($errorText.Trim()) { Write-Host $errorText }
    Write-Host ''
    docker compose exec -T relay hamachi network $networkId
} finally {
    $plainPassword = $null
    if ($passwordPointer -ne [IntPtr]::Zero) {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($passwordPointer)
    }
    $networkPassword.Dispose()
    if ($joinProcess) { $joinProcess.Dispose() }
}
Write-Host ''
Write-Host 'Once approved, enter both commands in the CS:S console:'
Write-Host 'net_usesocketsforloopback 1'
Write-Host 'connect 127.0.0.1:27016'
[void](Read-Host 'Press Enter to close this window')
