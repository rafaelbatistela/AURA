$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$root = $PSScriptRoot
$payload = Join-Path $root 'payload'
$pythonDir = Join-Path $payload 'python'
$engineDir = Join-Path $payload 'engine'
New-Item -ItemType Directory -Force -Path $pythonDir,$engineDir | Out-Null

function Get-File($url, $path) {
  if (Test-Path -LiteralPath $path) { return }
  $partial = "$path.download"
  Write-Host "Baixando $([IO.Path]::GetFileName($path))..."
  try {
    Invoke-WebRequest -Uri $url -OutFile $partial -UseBasicParsing
    Move-Item -LiteralPath $partial -Destination $path -Force
  } catch {
    Remove-Item -LiteralPath $partial -Force -ErrorAction SilentlyContinue
    throw
  }
}

if (-not (Test-Path (Join-Path $pythonDir 'python.exe'))) {
  $zip = Join-Path $payload 'python-embed.zip'
  Get-File 'https://www.python.org/ftp/python/3.14.10/python-3.14.10-embed-amd64.zip' $zip
  Expand-Archive -LiteralPath $zip -DestinationPath $pythonDir -Force
  Remove-Item -LiteralPath $zip -Force
  $pth = Get-ChildItem -LiteralPath $pythonDir -Filter '*._pth' | Select-Object -First 1
  if (-not $pth) { throw 'O pacote portátil do Python não contém o arquivo de configuração esperado.' }
  $lines = Get-Content -LiteralPath $pth.FullName
  if ($lines -notcontains '..\..') { $lines += '..\..' }
  Set-Content -LiteralPath $pth.FullName -Value $lines -Encoding Ascii
}

if (-not (Test-Path (Join-Path $engineDir 'llama-server.exe'))) {
  $zip = Join-Path $payload 'llama-cpp-win-cpu.zip'
  $temp = Join-Path $payload 'engine-extract'
  Get-File 'https://github.com/ggml-org/llama.cpp/releases/download/b13170/llama-b13170-bin-win-cpu-x64.zip' $zip
  Expand-Archive -LiteralPath $zip -DestinationPath $temp -Force
  $server = Get-ChildItem -LiteralPath $temp -Filter 'llama-server.exe' -Recurse | Select-Object -First 1
  if (-not $server) { throw 'O pacote do motor não contém llama-server.exe.' }
  Get-ChildItem -LiteralPath $server.Directory.FullName -Force | Copy-Item -Destination $engineDir -Recurse -Force
  Remove-Item -LiteralPath $temp -Recurse -Force
  Remove-Item -LiteralPath $zip -Force
}

if (-not (Test-Path (Join-Path $payload 'qwen2.5-1.5b.gguf'))) {
  Get-File 'https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf' (Join-Path $payload 'qwen2.5-1.5b.gguf')
}

$model = Get-Item (Join-Path $payload 'qwen2.5-1.5b.gguf')
$total = (Get-ChildItem -LiteralPath $payload -File -Recurse | Measure-Object -Property Length -Sum).Sum
if ($total -gt 5GB) { throw 'Os arquivos passaram do limite de 5 GB.' }
if ($model.Length -lt 500MB) { throw 'O modelo baixado parece incompleto; apague payload\qwen2.5-1.5b.gguf e tente novamente.' }
Write-Host ('Preparação concluída. Arquivos da Mini AURA: {0:N2} GB.' -f ($total / 1GB)) -ForegroundColor Green
Write-Host 'Depois disso, a Mini AURA pode funcionar sem internet.'
Write-Host 'Ejete o pendrive com segurança antes de removê-lo.'
