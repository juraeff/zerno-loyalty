$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$jar="$env:ANDROID_HOME\platforms\android-35\android.jar"
$env:PATH="$env:JAVA_HOME\bin;$env:ANDROID_HOME\build-tools\36.0.0;$env:PATH"
function Confirm-Step { if ($LASTEXITCODE) {throw "Build error $LASTEXITCODE"} }
New-Item -Force -ItemType Directory build,build/classes | Out-Null
javac -encoding UTF-8 --release 8 -cp $jar -d build/classes src/Main.java
Confirm-Step
jar cf build/classes.jar -C build/classes .
Confirm-Step
d8 --min-api 26 --lib $jar --output build build/classes.jar
Confirm-Step
aapt2 compile --dir res -o build/res.zip
Confirm-Step
aapt2 link build/res.zip -I $jar --manifest AndroidManifest.xml  -o build/base.apk
Confirm-Step
Push-Location build
aapt add base.apk classes.dex
Confirm-Step
zipalign -f 4 base.apk aligned.apk
Confirm-Step
if (!(Test-Path debug.jks)) {
 keytool -genkeypair -alias zerno -keystore debug.jks -storepass android -keypass android -keyalg RSA -validity 3650 -dname "CN=Zerno Demo"
 Confirm-Step
}
apksigner sign --ks debug.jks --ks-pass pass:android --out ZernoClub.apk aligned.apk
Confirm-Step
apksigner verify --verbose ZernoClub.apk
Confirm-Step
Pop-Location
