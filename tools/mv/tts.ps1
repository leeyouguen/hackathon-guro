# 사용: powershell -File tts.ps1 <lines.tsv> <outdir>
# lines.tsv: id<TAB>rate(-10~10)<TAB>text   (UTF-8)
param([string]$list, [string]$outdir)
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SelectVoice("Microsoft Heami Desktop")
$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(44100, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
foreach ($line in [System.IO.File]::ReadAllLines($list, [System.Text.Encoding]::UTF8)) {
  if (-not $line.Trim()) { continue }
  $p = $line.Split("`t")
  $s.Rate = [int]$p[1]
  $s.SetOutputToWaveFile((Join-Path $outdir ($p[0] + ".wav")), $fmt)
  $s.Speak($p[2])
}
$s.SetOutputToNull()
