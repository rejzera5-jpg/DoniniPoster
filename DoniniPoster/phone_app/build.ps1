# Сборка приложения «Donini Аккаунты» для Android (без Android Studio).
# Результат: app\web\DoniniAccounts.apk — программа отдаёт его телефону по ссылке /m/app.apk
# Каждая сборка = новая версия (versionCode +1). Рядом с APK пишется DoniniAccounts.json — по нему телефон
# видит обновление (с GitHub через любой интернет, или с этой программы по Wi‑Fi). Что нового — в notes.txt.
# Ключ подписи лежит ВНЕ папки программы (C:\Users\donin\DoniniAndroidBuild\signing.*), чтобы не попасть
# на публичный GitHub. НЕ удалять: без него обновление не встанет поверх старой версии.
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$tools = 'C:\Users\donin\DoniniAndroidBuild'
foreach ($n in 'signing.jks', 'signing.txt') {  # старое место ключа → безопасное
    if ((Test-Path "$here\$n") -and -not (Test-Path "$tools\$n")) { Move-Item "$here\$n" "$tools\$n" }
}
if ($args -notcontains '-same') {
    $mf = Get-Content "$here\AndroidManifest.xml" -Raw -Encoding utf8
    $code = [int]([regex]::Match($mf, 'versionCode="(\d+)"').Groups[1].Value) + 1
    $mf = $mf -replace 'versionCode="\d+"', "versionCode=`"$code`"" -replace 'versionName="[^"]*"', "versionName=`"1.$code`""
    [IO.File]::WriteAllText("$here\AndroidManifest.xml", $mf, (New-Object Text.UTF8Encoding $false))
}
$jdk = (Get-ChildItem "$tools\jdk" -Directory | Select-Object -First 1).FullName
$bt = (Get-ChildItem "$tools\bt" -Directory | Select-Object -First 1).FullName
$jar = (Get-ChildItem "$tools\pf" -Directory | Select-Object -First 1).FullName + '\android.jar'
$java = "$jdk\bin\java.exe"; $javac = "$jdk\bin\javac.exe"; $keytool = "$jdk\bin\keytool.exe"
$out = Join-Path $here 'build'
if (Test-Path $out) { Remove-Item -Recurse -Force $out }
New-Item -ItemType Directory -Force "$out\res", "$out\gen", "$out\classes", "$out\dex" | Out-Null

# ресурсы: только значок
New-Item -ItemType Directory -Force "$here\res\drawable" | Out-Null
Copy-Item "$here\..\app\web\icon.png" "$here\res\drawable\icon.png" -Force
& "$bt\aapt2.exe" compile --dir "$here\res" -o "$out\res\res.zip"; if ($LASTEXITCODE) { throw 'aapt2 compile' }
& "$bt\aapt2.exe" link -o "$out\base.apk" -I $jar --manifest "$here\AndroidManifest.xml" --java "$out\gen" `
    --min-sdk-version 28 --target-sdk-version 34 "$out\res\res.zip"; if ($LASTEXITCODE) { throw 'aapt2 link' }

# код
$src = Get-ChildItem "$here\src", "$out\gen" -Recurse -Filter *.java | ForEach-Object FullName
& $javac -encoding UTF-8 -source 8 -target 8 -nowarn -Xlint:-options -bootclasspath "$jar;$bt\core-lambda-stubs.jar" -d "$out\classes" @src; if ($LASTEXITCODE) { throw 'javac' }
$classes = Get-ChildItem "$out\classes" -Recurse -Filter *.class | ForEach-Object FullName
& $java -cp "$bt\lib\d8.jar" com.android.tools.r8.D8 --release --min-api 28 --lib $jar --output "$out\dex" @classes; if ($LASTEXITCODE) { throw 'd8' }

Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem
$z = [System.IO.Compression.ZipFile]::Open("$out\base.apk", 'Update')
[System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($z, "$out\dex\classes.dex", 'classes.dex') | Out-Null
$z.Dispose()
& "$bt\zipalign.exe" -f -p 4 "$out\base.apk" "$out\aligned.apk"; if ($LASTEXITCODE) { throw 'zipalign' }

# подпись
$ks = "$tools\signing.jks"; $pwf = "$tools\signing.txt"
if (-not (Test-Path $ks)) {
    $pw = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 24 | ForEach-Object { [char]$_ })
    Set-Content $pwf $pw -Encoding ascii
    & $keytool -genkeypair -keystore $ks -alias donini -keyalg RSA -keysize 2048 -validity 10000 `
        -storepass $pw -keypass $pw -dname 'CN=Donini Accounts' | Out-Null; if ($LASTEXITCODE) { throw 'keytool' }
}
$pw = (Get-Content $pwf -Raw).Trim()
$apk = "$here\..\app\web\DoniniAccounts.apk"
& $java -jar "$bt\lib\apksigner.jar" sign --ks $ks --ks-pass "pass:$pw" --key-pass "pass:$pw" --out $apk "$out\aligned.apk"; if ($LASTEXITCODE) { throw 'apksigner' }
& $java -jar "$bt\lib\apksigner.jar" verify $apk; if ($LASTEXITCODE) { throw 'verify' }
Remove-Item "$apk.idsig" -ErrorAction SilentlyContinue
$mf = Get-Content "$here\AndroidManifest.xml" -Raw -Encoding utf8
$info = [ordered]@{
    versionCode = [int]([regex]::Match($mf, 'versionCode="(\d+)"').Groups[1].Value)
    versionName = [regex]::Match($mf, 'versionName="([^"]*)"').Groups[1].Value
    notes = if (Test-Path "$here\notes.txt") { (Get-Content "$here\notes.txt" -Raw -Encoding utf8).Trim() } else { '' }
    size = (Get-Item $apk).Length
}
[IO.File]::WriteAllText("$here\..\app\web\DoniniAccounts.json", ($info | ConvertTo-Json), (New-Object Text.UTF8Encoding $false))
Remove-Item -Recurse -Force $out
"OK: версия $($info.versionName) (код $($info.versionCode)) → $((Resolve-Path $apk).Path)  $([math]::Round($info.size/1KB)) KB"
# каждая сборка сразу уходит на GitHub как обновление (если токен уже сохранён; -nopublish — не отправлять)
if ($args -notcontains '-nopublish') {
    if (Test-Path (Join-Path $env:LOCALAPPDATA 'DoniniPoster\github_token.sec')) {
        & "$here\..\Отправить_на_GitHub.ps1" -Message "Donini Аккаунты $($info.versionName): $(($info.notes -split "`n")[0])"
    } else {
        'На GitHub не отправлено: один раз запустите Отправить_на_GitHub.bat сами (спросит токен) — дальше будет отправляться само.'
    }
}
