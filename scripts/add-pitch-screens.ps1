$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$qa=Join-Path $root 'local-data/pitch-screens-qa'
$source=Join-Path $root 'docs/pitching/skaya-skynet-signal-onewave_2811_2.pptx'
$output=Join-Path $root 'docs/pitching/skaya-skynet-signal-onewave_2811_2_screens.pptx'
$app=New-Object -ComObject PowerPoint.Application
$deck=$app.Presentations.Open($source,-1,0,0)
function Add-Screen($slide,$name,$left,$top,$width,$height) {
    $frame=$slide.Shapes.AddShape(5,$left-6,$top-6,$width+12,$height+12)
    $frame.Name='Skaya screen frame '+$name
    $frame.Adjustments.Item(1)=0.06
    $frame.Fill.ForeColor.RGB=16777215
    $frame.Line.ForeColor.RGB=13886679
    $frame.Line.Weight=0.75
    $frame.Shadow.Visible=-1
    $frame.Shadow.Transparency=0.9
    $frame.Shadow.Blur=12
    $frame.Shadow.OffsetX=1
    $frame.Shadow.OffsetY=4
    $pic=$slide.Shapes.AddPicture((Join-Path $qa ($name+'.png')),0,-1,$left,$top,$width,$height)
    $pic.Name='Skaya screenshot '+$name
    $pic.AlternativeText='Скриншот работающего интерфейса Скаи: '+$name
}
function Add-Caption($slide,$text,$left,$top,$width) {
    $s=$slide.Shapes.AddTextbox(1,$left,$top,$width,22)
    $s.Name='Skaya screenshot caption'
    $s.TextFrame.MarginLeft=0; $s.TextFrame.MarginRight=0
    $s.TextFrame.MarginTop=0; $s.TextFrame.MarginBottom=0
    $s.TextFrame.TextRange.Text=$text
    $s.TextFrame.TextRange.Font.Name='Arial'
    $s.TextFrame.TextRange.Font.Size=11
    $s.TextFrame.TextRange.Font.Color.RGB=4679241
    $s.TextFrame.TextRange.ParagraphFormat.Alignment=2
}
try {
    $measure=@()
    foreach($n in @(2,3,5,6)) {
        $slide=$deck.Slides.Item($n)
        $textShapes=@()
        foreach($shape in $slide.Shapes) {
            if($shape.HasTextFrame -eq -1 -and $shape.TextFrame.HasText -eq -1) { $textShapes+=,$shape }
        }
        if($textShapes.Count -ne 9) { throw "Unexpected text structure on slide $n" }
        $y=163
        for($i=3;$i -lt 9;$i+=2) {
            $label=$textShapes[$i]; $body=$textShapes[$i+1]
            $label.Left=48; $label.Top=[single]$y; $label.Width=548; $label.Height=24
            $label.TextFrame.VerticalAnchor=1
            $label.TextFrame.TextRange.Font.Size=17
            $body.Left=48; $body.Top=[single]($y+28); $body.Width=548; $body.Height=250
            $body.TextFrame.MarginLeft=0; $body.TextFrame.MarginRight=0
            $body.TextFrame.MarginTop=0; $body.TextFrame.MarginBottom=0
            $body.TextFrame.WordWrap=-1; $body.TextFrame.VerticalAnchor=1
            $body.TextFrame.TextRange.Font.Size=18
            $body.TextFrame.TextRange.ParagraphFormat.SpaceBefore=0
            $body.TextFrame.TextRange.ParagraphFormat.SpaceAfter=0
            $h=[math]::Ceiling($body.TextFrame.TextRange.BoundHeight)+3
            $body.Height=[single]$h
            $measure+=@{slide=$n;label=$label.TextFrame.TextRange.Text;top=$body.Top;bottom=($body.Top+$h);height=$h}
            $y=$body.Top+$h+19
        }
        if(($y-19) -gt 521) { throw "Text exceeds bottom on slide $n : $y" }
        switch($n) {
            2 { Add-Screen $slide 'tariff' 646 174 258 317.6; Add-Caption $slide 'Подбор тарифа прямо в чате' 635 504 280 }
            3 { Add-Screen $slide 'mcp-agent' 625 174 290 94.53; Add-Screen $slide 'mcp-web' 696 289 141 191; Add-Caption $slide 'Одна беседа: сайт и MCP' 625 501 290 }
            5 { Add-Screen $slide 'address' 646 174 258 314.9; Add-Caption $slide 'Адрес даже в другой раскладке' 630 503 290 }
            6 { Add-Screen $slide 'analysis' 655 180 240 313.5; Add-Caption $slide 'Краткий анализ диалога для владельца' 610 506 320 }
        }
    }
    $deck.SaveAs($output,24)
    foreach($n in @(2,3,5,6)) {
        $deck.Slides.Item($n).Export((Join-Path $qa ('after-'+$n+'.png')),'PNG',1600,900)
    }
    $measure | ConvertTo-Json -Depth 5 | Set-Content -Encoding UTF8 (Join-Path $qa 'text-measurements.json')
    Write-Output ('Saved and rendered: '+$output)
} finally { $deck.Close() }
