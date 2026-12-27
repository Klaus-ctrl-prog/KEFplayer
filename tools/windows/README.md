# Portables Windows-Paket bauen

Die ZIP enthält `RoomEQ Player.exe`, `LIESMICH.txt` und den Ordner `_internal` mit
Python, Tcl/Tk, Bibliotheken und Lizenzen. Der Doppelklick öffnet die Oberfläche.
Die gleiche EXE nimmt Befehle der Kommandozeile entgegen.

Windows kann die unsignierte EXE blockieren. Lass die Sicherheitseinstellungen
unverändert. Der [Start aus dem Python-Quellpaket](../../README.md#wenn-windows-die-exe-blockiert)
ist kostenlos und erfordert keinen eigenen EXE-Bau.

## Umgebung vorbereiten

Der geprüfte Aufbau verwendet Windows x64, CPython 3.12.10 von python.org mit
Tcl/Tk und pip 25.0.1. Verwende einen sauberen Checkout des gewünschten
Quellstands. Führe die folgenden Befehle im Projektordner in PowerShell aus.
Der Ausgabeordner muss neu sein und außerhalb des Checkouts liegen.

```powershell
$work = Join-Path (Split-Path (Get-Location).Path -Parent) "KEF-Windows"
$wheels = Join-Path $work "Wheels"
$out = Join-Path $work "Bau"
```

Wenn die 13 geprüften Wheels schon vorhanden sind, setze `$wheels` auf diesen
Ordner. Sonst kann der folgende einmalige Abruf sie anhand der in
`requirements-build.txt` festgehaltenen SHA-256-Werte auswählen. Dafür wird
`aria2c.exe` benötigt. Setze bei Bedarf `$aria` auf den vollständigen Pfad.
Die Abfrage bei PyPI liest nur die Versionsdaten. Der Downloadmanager prüft
jedes Paket vor der Installation.

```powershell
$aria = (Get-Command aria2c.exe -ErrorAction Stop).Source
New-Item -ItemType Directory -Path $wheels -Force | Out-Null
foreach ($line in Get-Content -LiteralPath .\tools\windows\requirements-build.txt) {
    if (!$line -or $line.StartsWith("#")) { continue }
    if ($line -notmatch '^([\w-]+)==([\d.]+) --hash=sha256:([a-f0-9]{64})$') {
        throw "Unbekanntes Zeilenformat"
    }
    $name, $version, $sha = $Matches[1], $Matches[2], $Matches[3]
    $metadata = Invoke-RestMethod "https://pypi.org/pypi/$name/$version/json"
    $wheel = @($metadata.urls | Where-Object { $_.digests.sha256 -eq $sha })
    if ($wheel.Count -ne 1 -or $wheel[0].filename -notmatch '^[\w.-]+\.whl$' -or
        $wheel[0].url -notlike 'https://files.pythonhosted.org/*') {
        throw "Kein eindeutiges Wheel für $name"
    }
    $filename, $url = $wheel[0].filename, $wheel[0].url
    & $aria --disable-ipv6=true --async-dns=false --check-certificate=true -c -x 16 -s 16 -j 1 -k 1M `
        --file-allocation=none --max-tries=0 --retry-wait=3 "--checksum=sha-256=$sha" `
        -d $wheels -o $filename $url
    if ($LASTEXITCODE) { throw "Download fehlgeschlagen für $name" }
}
```

## Offline bauen

```powershell
py -3.12 -I -B .\tools\windows\build_windows.py --wheels $wheels --out $out
if ($LASTEXITCODE) { throw "Build fehlgeschlagen" }
Get-ChildItem -LiteralPath (Join-Path $out "Paket")
```

Das Skript prüft die Hashes vor dem Bau, erzeugt eine eigene Umgebung und
installiert nur lokale Wheels. PyInstaller liest `kefplayer.spec` und erzeugt ein
Verzeichnispaket ohne UPX. Das Skript sortiert die Einträge, setzt feste
Zeitstempel, prüft die ZIP und legt die Prüfsumme daneben ab. Die ZIP ist
unsigniert. Bauumgebung, Cache und Zwischenstände bleiben außerhalb der ZIP.

Für einen zweiten Lauf einen anderen neuen Ausgabeordner wählen und die
Prüfsummen der ZIPs vergleichen. Abweichende Python-Versionen, Bibliotheken
oder Systemdateien können die Binärdateien ändern.

## Vor einer Veröffentlichung

1. Die Dateiliste einschließlich der eingebetteten Python-Archive prüfen.
   Keine lokalen Pfade, Gerätekennungen, Nutzerprofile, Logs oder Zugangsdaten
   übernehmen. Die Lizenztexte der Bibliotheken erhalten.
2. Auf einem sauberen Windows-Konto ohne Python die ZIP in einen leeren Ordner
   entpacken. Bei einer Blockade die genaue Windows-Meldung festhalten und
   stoppen. Die Schutzfunktionen aktiviert lassen.
3. Die EXE doppelklicken. Das Profil muss neutral sein. Ein separates lokales
   Testprofil laden, dann wieder „Neutral“ wählen. Kein Gerät suchen und
   nichts abspielen. Das Testprofil bleibt außerhalb der ZIP.
4. Im entpackten Ordner `& ".\RoomEQ Player.exe" --version`, `& ".\RoomEQ Player.exe" --help`
   und `& ".\RoomEQ Player.exe" --selftest` prüfen. Der Selbsttest zeigt kurz das
   Fenster und beendet es. Den geprüften Hash, die Windows-Version und das
   Ergebnis gemeinsam dokumentieren.

## Manuelle Prüfung auf einem frischen Windows-Rechner

„Windows portable smoke test“ auf dem geprüften Commit starten. Der Auftrag hat nur
Leserechte und baut lokal auf dem Runner. Er protokolliert den Hash, entpackt das ZIP,
prüft Version, Hilfe und Fenster über den Selbsttest und sendet zwei Sekunden digitale
Stille per HTTP an einen Simulator auf 127.0.0.1. Der Test verlangt dieselben FLAC-Bytes
sowie Start und Ende. Er verwendet keine Gerätesuche. Der Test prüft das neu gebaute
Paket. Bei abweichendem Hash bleibt die lokale ZIP gesondert zu prüfen.

Auf einem frischen Windows-Testkonto mit der geprüften Build-Umgebung lässt sich die
konkrete entpackte ZIP über den folgenden Aufruf testen.

~~~powershell
& "$out/umgebung/Scripts/python.exe" -I -B tools/windows/smoke.py --exe "C:\Test\RoomEQ Player\RoomEQ Player.exe"
~~~

Bei einer Blockade stoppen und Schutzfunktionen aktiviert lassen. Doppelklick,
Gerätetest und Windows-Warnungen für heruntergeladene Dateien bleiben Handarbeit.
