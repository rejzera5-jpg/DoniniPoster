# Отправить правки на GitHub как обновление (одним изменением). После этого:
#  • программы на других ПК увидят «Есть обновление» (версия app/VERSION сама увеличивается: 5.0.0 → 5.0.1);
#  • телефоны с «Donini Аккаунты» увидят новую версию приложения.
# Отправляются ТОЛЬКО изменённые файлы кода: app/, extension/, plugins/, setup/, phone_app/ (исходники) и файлы в корне.
# Папка data/ (настройки, аккаунты, пароли, очереди) НИКОГДА не отправляется. Удалённое на ПК на GitHub не удаляется.
#
# Первый раз запустите сами (двойной щелчок → «Выполнить с помощью PowerShell»): попросит GitHub-токен.
# Токен: github.com → Settings → Developer settings → Personal access tokens → Fine-grained →
#        Repository access: DoniniPoster → Permissions: Contents = Read and write.
# Токен хранится зашифрованным Windows (только под вашей учётной записью): %LOCALAPPDATA%\DoniniPoster\github_token.sec
param([string]$Message = '', [switch]$DryRun)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$repo = (Get-Content "$root\app\update_source.txt" -Raw).Trim()
$branch = 'main'
$prefix = 'DoniniPoster/'
$tokDir = Join-Path $env:LOCALAPPDATA 'DoniniPoster'
$tokFile = Join-Path $tokDir 'github_token.sec'

# ---------- какие файлы ----------
$include = @('app', 'extension', 'plugins', 'setup', 'phone_app\src', 'phone_app\res')
$rootFiles = @('Запуск.bat', 'run.pyw', 'requirements.txt', 'Инструкция.txt', 'ЧТО_НОВОГО.txt',
    'phone_app\AndroidManifest.xml', 'phone_app\build.ps1', 'phone_app\publish.ps1', 'phone_app\notes.txt', 'Отправить_на_GitHub.ps1')
$skip = '\\__pycache__\\|\.pyc$|\.tmp$|\.log$|\\build\\|signing\.|\.sec$|\.idsig$'

function Get-Local {
    $out = [ordered]@{}
    foreach ($d in $include) {
        if (-not (Test-Path "$root\$d")) { continue }
        Get-ChildItem "$root\$d" -Recurse -File | Where-Object { $_.FullName -notmatch $skip } | ForEach-Object {
            $out[$_.FullName.Substring($root.Length + 1).Replace('\', '/')] = $_.FullName
        }
    }
    foreach ($f in $rootFiles) { if (Test-Path "$root\$f") { $out[$f.Replace('\', '/')] = "$root\$f" } }
    return $out
}

function Get-BlobSha([byte[]]$b) {
    $head = [Text.Encoding]::ASCII.GetBytes("blob $($b.Length)`0")
    $sha = [Security.Cryptography.SHA1]::Create()
    $all = New-Object byte[] ($head.Length + $b.Length)
    [Array]::Copy($head, $all, $head.Length); [Array]::Copy($b, 0, $all, $head.Length, $b.Length)
    return (($sha.ComputeHash($all) | ForEach-Object { $_.ToString('x2') }) -join '')
}

# ---------- токен ----------
if (-not (Test-Path $tokFile) -and $DryRun) {
    $H = @{ 'User-Agent' = 'DoniniPoster-publish'; Accept = 'application/vnd.github+json' }
} elseif (-not (Test-Path $tokFile)) {
    if ([Console]::IsInputRedirected) {
        Write-Output 'НУЖЕН ТОКЕН: запустите Отправить_на_GitHub.ps1 один раз сами — он спросит GitHub-токен.'
        exit 2
    }
    New-Item -ItemType Directory -Force $tokDir | Out-Null
    $s = Read-Host 'Вставьте GitHub-токен (символы не видны)' -AsSecureString
    $s | ConvertFrom-SecureString | Set-Content $tokFile
}
if (Test-Path $tokFile) {
    $tok = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR((Get-Content $tokFile | ConvertTo-SecureString)))
    $H = @{ Authorization = "Bearer $tok"; 'User-Agent' = 'DoniniPoster-publish'; Accept = 'application/vnd.github+json' }
}
$api = "https://api.github.com/repos/$repo"
function Invoke-Gh($method, $url, $body) {
    if ($null -eq $body) { return Invoke-RestMethod $url -Method $method -Headers $H }
    return Invoke-RestMethod $url -Method $method -Headers $H -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes(($body | ConvertTo-Json -Depth 6)))
}

# ---------- что изменилось ----------
$ref = Invoke-Gh GET "$api/git/ref/heads/$branch" $null
$base = Invoke-Gh GET $ref.object.url $null
$tree = Invoke-Gh GET "$api/git/trees/$($base.tree.sha)?recursive=1" $null
$remote = @{}
foreach ($t in $tree.tree) { if ($t.type -eq 'blob') { $remote[$t.path] = $t.sha } }

$local = Get-Local
$changed = New-Object System.Collections.ArrayList
foreach ($k in $local.Keys) {
    $bytes = [IO.File]::ReadAllBytes($local[$k])
    if ($remote[$prefix + $k] -ne (Get-BlobSha $bytes)) { [void]$changed.Add($k) }
}
if ($changed.Count -eq 0) { Write-Output 'На GitHub уже всё самое новое — отправлять нечего.'; exit 0 }

# правка программы (не только телефона) → номер версии программы +1, иначе другие ПК не увидят обновление
$prog = @($changed | Where-Object { $_ -notmatch '^phone_app/' -and $_ -notmatch '^app/web/DoniniAccounts\.' -and $_ -ne 'app/VERSION' })
$verFile = "$root\app\VERSION"
$ver = (Get-Content $verFile -Raw).Trim()
if ($prog.Count -gt 0 -and -not $DryRun) {
    $remoteVer = ''
    try { $remoteVer = ([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((Invoke-Gh GET "$api/contents/${prefix}app/VERSION?ref=$branch" $null).content))).Trim() } catch { }
    if ($remoteVer -eq '' -or [version]($ver -replace '[^\d.]', '') -le [version]($remoteVer -replace '[^\d.]', '')) {
        $p = (($(if ($remoteVer) { $remoteVer } else { $ver })) -replace '[^\d.]', '').Split('.')
        while ($p.Count -lt 3) { $p += '0' }
        $p[2] = [string]([int]$p[2] + 1)
        $ver = ($p[0..2] -join '.')
        [IO.File]::WriteAllText($verFile, $ver, (New-Object Text.UTF8Encoding $false))
    }
    if (-not $changed.Contains('app/VERSION')) { [void]$changed.Add('app/VERSION') }
}

Write-Output "Изменено файлов: $($changed.Count)"
$changed | Select-Object -First 30 | ForEach-Object { Write-Output "  • $_" }
if ($DryRun) { Write-Output '(проверка — ничего не отправлено)'; exit 0 }

# ---------- одно изменение (commit) ----------
$items = @()
foreach ($k in $changed) {
    $b64 = [Convert]::ToBase64String([IO.File]::ReadAllBytes($local[$k]))
    $blob = Invoke-Gh POST "$api/git/blobs" @{ content = $b64; encoding = 'base64' }
    $items += @{ path = $prefix + $k; mode = '100644'; type = 'blob'; sha = $blob.sha }
}
$newTree = Invoke-Gh POST "$api/git/trees" @{ base_tree = $base.tree.sha; tree = $items }
$phone = ''
if (Test-Path "$root\app\web\DoniniAccounts.json") { $phone = ' · телефон ' + (Get-Content "$root\app\web\DoniniAccounts.json" -Raw -Encoding utf8 | ConvertFrom-Json).versionName }
if (-not $Message) { $Message = 'Обновление' }
$commit = Invoke-Gh POST "$api/git/commits" @{ message = "$Message (программа $ver$phone)"; tree = $newTree.sha; parents = @($ref.object.sha) }
Invoke-Gh PATCH "$api/git/refs/heads/$branch" @{ sha = $commit.sha } | Out-Null
Write-Output "Готово: отправлено на GitHub — программа $ver$phone."
Write-Output 'Другие ПК увидят обновление в программе, телефоны — уведомлением в течение ~15 минут (или сразу: ⋮ → «Проверить обновления»).'
