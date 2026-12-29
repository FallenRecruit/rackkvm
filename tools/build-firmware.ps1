# Build the Pico firmware on Windows with the portable tools in ~\pico-tools.
# Output goes to ~\pico-tools\build, outside the synced project folder.
$t = Join-Path $env:USERPROFILE 'pico-tools'
$cmake = Get-ChildItem "$t\cmake\*\bin\cmake.exe" | Select-Object -First 1
$env:PATH = "$t\arm\bin;$t\ninja;$($cmake.DirectoryName);$env:PATH"
$fw = Join-Path $PSScriptRoot '..\firmware'

& $cmake -S $fw -B "$t\build" -G Ninja -DCMAKE_BUILD_TYPE=Release `
    "-DPICO_SDK_PATH=$t\pico-sdk" "-Dpioasm_DIR=$t\sdk-tools\pioasm" `
    "-Dpicotool_DIR=$t\picotool\picotool"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $cmake --build "$t\build"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Write-Output "Firmware: $t\build\multikvm_pico.uf2"
