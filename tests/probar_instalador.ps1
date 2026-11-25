# Prueba del instalador (dist\Mostrador-Instalador.exe), en Windows:
#   1. Instala en silencio, sin permisos de administrador.
#   2. Quedan Mostrador.exe, app\ y python\, y el icono del escritorio.
#   3. Mostrador.exe abre el programa y responde.
#   4. Se desinstala y no queda nada.
$ErrorActionPreference = 'Stop'

$base = if ($env:RUNNER_TEMP) { $env:RUNNER_TEMP } else { [IO.Path]::GetTempPath() }
$dir = Join-Path $base 'prueba_instalador'
$datos = Join-Path $base 'prueba_instalador_datos'
foreach ($d in $dir, $datos) { if (Test-Path $d) { Remove-Item -Recurse -Force $d } }

$p = Start-Process dist\Mostrador-Instalador.exe -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', "/DIR=$dir" -Wait -PassThru
if ($p.ExitCode -ne 0) { throw "El instalador termino con codigo $($p.ExitCode)" }
foreach ($f in 'Mostrador.exe', 'app\Mostrador.pyw', 'python\pythonw.exe', 'lib\lib.txt', 'unins000.exe') {
    if (-not (Test-Path (Join-Path $dir $f))) { throw "El instalador no dejo $f" }
}
$lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Mostrador.lnk'
if (-not (Test-Path $lnk)) { throw 'El instalador no creo el icono del escritorio' }
$destino = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk).TargetPath
if ($destino -ne (Join-Path $dir 'Mostrador.exe')) { throw "El icono apunta a $destino" }

$env:MOSTRADOR_DATOS = $datos
$env:MOSTRADOR_PUERTO = '8098'
$env:MOSTRADOR_URL_RELEASES = 'http://127.0.0.1:9/no-buscar'
Start-Process (Join-Path $dir 'Mostrador.exe') -ArgumentList '--no-abrir' -WorkingDirectory $dir
$version = $null
for ($i = 0; $i -lt 30 -and -not $version; $i++) {
    Start-Sleep 2
    try { $version = (Invoke-RestMethod 'http://127.0.0.1:8098/ping' -TimeoutSec 3).version } catch { }
}
Get-Process pythonw -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$dir*" } | Stop-Process -Force
if (-not $version) { throw 'Instalado con el instalador, Mostrador.exe no abre el programa' }
if ($env:VERSION -and $version -ne $env:VERSION) { throw "Version instalada $version, se esperaba $env:VERSION" }
Write-Output "Instalado y abierto con Mostrador.exe: version $version"

Start-Sleep 2
$u = Start-Process (Join-Path $dir 'unins000.exe') -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -Wait -PassThru
for ($i = 0; $i -lt 15 -and (Test-Path $dir); $i++) { Start-Sleep 1 }     # el desinstalador termina en segundo plano
if (Test-Path $dir) { throw 'Despues de desinstalar quedo la carpeta' }
if (Test-Path $lnk) { throw 'Despues de desinstalar quedo el icono del escritorio' }
Write-Output "Instalador OK (desinstalacion: codigo $($u.ExitCode))"
