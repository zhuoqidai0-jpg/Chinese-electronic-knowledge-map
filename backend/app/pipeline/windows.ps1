Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null=[Windows.Graphics.Imaging.BitmapDecoder,Windows.Foundation,ContentType=WindowsRuntime]
$methods=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 }
$generic=$methods | Where-Object { $_.IsGenericMethod -and $_.GetGenericArguments().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
function Receive-Result($operation,[type]$type) {
  $task=$generic.MakeGenericMethod($type).Invoke($null,@($operation))
  $task.GetAwaiter().GetResult()
}
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
while ($encoded = [Console]::ReadLine()) {
    $original=[IO.MemoryStream]::new([Convert]::FromBase64String($encoded))
    $img=[Drawing.Image]::FromStream($original)
    $original.Dispose()
    $img.RotateFlip([Drawing.RotateFlipType]::Rotate90FlipNone)
    $small=New-Object Drawing.Bitmap($img,1133,1600)
    $ms=New-Object IO.MemoryStream
    $small.Save($ms,[Drawing.Imaging.ImageFormat]::Png)
    $img.Dispose()
    $small.Dispose()
    $ms.Position=0
    $stream=[IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($ms)
    $decoder=Receive-Result ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap=Receive-Result ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $result=Receive-Result ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
    $lines=foreach($line in $result.Lines){ $line.Text }
    $bitmap.Dispose()
    $stream.Dispose()
    $ms.Dispose()
    $text = [string]::Join([Environment]::NewLine, [string[]]@($lines))
    [Console]::WriteLine([Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($text)))
}
