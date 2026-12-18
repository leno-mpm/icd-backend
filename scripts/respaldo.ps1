# Respaldo de ICD_v2: vuelca Postgres (datos reales de SAAC) y comprime
# pipeline/output (scraping + comentarios + resultados ya calculados) hacia
# la carpeta de Google Drive del proyecto -fuera de esta maquina, que es
# el punto 12 de la auditoria ("respaldo de base de datos y archivos fuera
# del servidor"-. Pensado para correr a mano o desde el Programador de
# tareas de Windows (ver tarea "ICD_v2 - Respaldo diario").
#
# Si Postgres no esta corriendo en el momento en que se dispara la tarea
# programada, se omite solo esa parte (no se levanta Docker solo) y se
# deja constancia en el log -el respaldo de pipeline/output sigue igual.

$ErrorActionPreference = "Stop"

$repoBackend = "C:\Users\asus\Documents\Milena\Trabajo\CIAP\icd-backend"
$destino = "G:\Mi unidad\Investigación\Índice de Calidad Docente\Respaldos_ICD_v2"
$fecha = Get-Date -Format "yyyy-MM-dd_HHmm"
$diasRetener = 14

New-Item -ItemType Directory -Force -Path $destino | Out-Null

$log = Join-Path $destino "respaldo.log"
function Escribir-Log($msg) {
    $linea = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $msg"
    Add-Content -Path $log -Value $linea -Encoding utf8
    Write-Host $linea
}

Escribir-Log "=== Iniciando respaldo ==="

# --- 1) Postgres (solo si el contenedor ya esta corriendo) ---
Push-Location $repoBackend
try {
    $cid = (docker compose ps -q postgres 2>$null)
    if ($cid) { $cid = $cid.Trim() }
    $corriendo = $false
    if ($cid) {
        $running = docker inspect -f "{{.State.Running}}" $cid 2>$null
        $corriendo = ($running -eq "true")
    }
} catch {
    $corriendo = $false
}

if ($corriendo) {
    $dumpPath = Join-Path $destino "icd_postgres_$fecha.sql"
    docker compose exec -T postgres pg_dump -U icd -d icd *> $dumpPath
    if ((Test-Path $dumpPath) -and (Get-Item $dumpPath).Length -gt 0) {
        Compress-Archive -Path $dumpPath -DestinationPath "$dumpPath.zip" -Force
        Remove-Item $dumpPath
        Escribir-Log "Postgres respaldado -> $dumpPath.zip"
    } else {
        Escribir-Log "ADVERTENCIA: pg_dump fallo o genero un archivo vacio"
    }
} else {
    Escribir-Log "Postgres no esta corriendo ahora mismo (docker compose up -d postgres en $repoBackend) - se omite el respaldo de la base esta vez"
}
Pop-Location

# --- 2) pipeline/output (scraping real + comentarios + resultados ya calculados) ---
$pipelineOutput = Join-Path $repoBackend "pipeline\output"
if (Test-Path $pipelineOutput) {
    $zipPath = Join-Path $destino "pipeline_output_$fecha.zip"
    Compress-Archive -Path "$pipelineOutput\*" -DestinationPath $zipPath -Force
    Escribir-Log "pipeline/output respaldado -> $zipPath"
} else {
    Escribir-Log "ADVERTENCIA: no se encontro $pipelineOutput"
}

# --- 3) Rotar respaldos viejos (quedarse solo con los ultimos $diasRetener dias) ---
Get-ChildItem -Path $destino -Filter "icd_postgres_*.zip" -ErrorAction SilentlyContinue |
    Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-$diasRetener) } |
    Remove-Item -Force
Get-ChildItem -Path $destino -Filter "pipeline_output_*.zip" -ErrorAction SilentlyContinue |
    Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-$diasRetener) } |
    Remove-Item -Force

Escribir-Log "=== Respaldo terminado ==="
