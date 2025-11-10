Param()

function Test-HasCommand($name) { (Get-Command $name -ErrorAction SilentlyContinue) -ne $null }

if (Test-HasCommand gcc) {
    Write-Host "Building ds_backend.dll with gcc..."
    $args = @('-shared', '-o', '..\\c_core\\ds_backend.dll', '-Wl,--out-implib,libds_backend.a', '-fPIC', '..\\c_core\\warehouse.c', '..\\c_core\\queue.c', '..\\c_core\\inventory.c', '..\\c_core\\warehouse_exports.c', '..\\c_core\\queue_exports.c')
    & gcc @args
    if ($LASTEXITCODE -ne 0) { Write-Error "Build failed"; exit $LASTEXITCODE }
    Write-Host "DLL built: c_core\ds_backend.dll"
} else {
    Write-Host "No gcc found. Install MSYS2/MinGW and run this from the MinGW64 shell, or use Visual Studio's cl.exe."
    Write-Host "MSYS2: https://www.msys2.org/"
}
