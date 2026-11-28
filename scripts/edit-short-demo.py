"""Cut the supplied real screencast; never synthesise product results."""
from pathlib import Path
import json
import shutil
import subprocess

ROOT=Path(__file__).resolve().parent.parent
FF=ROOT/'local-data/pitch-tools/ffmpeg.exe'
PROBE=ROOT/'local-data/pitch-tools/ffprobe.exe'
SOURCE=ROOT/'docs/pitching/Skaya_go.mp4'
OUTPUT=ROOT/'docs/pitching/Skaya_demo_60s.mp4'
QA=ROOT/'local-data/short-video-qa';QA.mkdir(exist_ok=True)
shutil.copyfile('C:/Windows/Fonts/arial.ttf',QA/'arial.ttf')

# start/end refer to the supplied recording. Long narration/typing pauses are cut.
segments=[
 (11.8,16.0,1.4,'Чат с виртуальным помощником'),
 (28.0,34.0,1.5,'Адрес: раскладка и точные подсказки'),
 (38.1,41.0,1.2,'Статус дома и потребности'),
 (41.0,45.5,1.0,'Подбор тарифа с объяснением условий'),
 (45.5,52.4,1.5,'Роутер в выбранном комплекте'),
 (55.2,60.2,1.7,'Подтверждение email'),
 (61.5,63.5,1.0,'Код приходит на почту'),
 (65.2,71.8,1.4,'Согласие и тестовая заявка'),
 (73.3,78.5,1.0,'Выбранный комплект — в письме'),
 (85.6,90.8,1.5,'Отдельно: проверка своего роутера'),
 (92.2,98.2,1.0,'Ограничения портов и покрытия Wi-Fi'),
 (113.0,118.8,1.3,'Продолжение через MCP'),
 (124.7,128.0,1.1,'Панель владельца: модели'),
 (128.4,131.6,1.0,'Разговоры и краткий анализ'),
 (132.2,135.5,1.0,'Управление инструкциями Скаи'),
]
filters=[];timeline=[];cursor=0
for index,(start,end,speed,label) in enumerate(segments):
    text=QA/f'label-{index:02}.txt';text.write_text(label,encoding='utf-8')
    textpath=text.relative_to(ROOT).as_posix()
    filters.append(f"[0:v]trim=start={start}:end={end},setpts=(PTS-STARTPTS)/{speed},fps=24,setsar=1,drawtext=fontfile=local-data/short-video-qa/arial.ttf:textfile={textpath}:fontsize=29:fontcolor=white:box=1:boxcolor=0x243b2f@0.96:boxborderw=16:x=54:y=990[v{index}]")
    length=(end-start)/speed
    timeline.append({'source_start':start,'source_end':end,'speed':speed,'output_start':round(cursor,3),'output_end':round(cursor+length,3),'label':label})
    cursor+=length
filters.append(''.join(f'[v{i}]' for i in range(len(segments)))+f'concat=n={len(segments)}:v=1:a=0,format=yuv420p[out]')
filterpath=QA/'edit-filter.txt';filterpath.write_text(';\n'.join(filters),encoding='utf-8')
assert cursor<59, cursor
command=[str(FF),'-y','-hide_banner','-loglevel','warning','-i',str(SOURCE),'-filter_complex',';'.join(filters),'-map','[out]','-an','-sn','-dn','-map_metadata','-1','-map_chapters','-1','-c:v','libx264','-preset','slow','-crf','19','-maxrate','2200k','-bufsize','4400k','-pix_fmt','yuv420p','-movflags','+faststart',str(OUTPUT)]
print('Expected duration:',round(cursor,3),'seconds',flush=True)
subprocess.run(command,cwd=ROOT,check=True)
probe=json.loads(subprocess.check_output([str(PROBE),'-v','error','-show_format','-show_streams','-of','json',str(OUTPUT)]))
duration=float(probe['format']['duration']);size=OUTPUT.stat().st_size
assert 0<duration<=60,duration
assert size<20_000_000,size
assert [s['codec_type'] for s in probe['streams']]==['video']
assert probe['streams'][0]['codec_name']=='h264'
subprocess.run([str(FF),'-v','error','-i',str(OUTPUT),'-f','null','-'],check=True)
report={'source':str(SOURCE.relative_to(ROOT)),'output':str(OUTPUT.relative_to(ROOT)),'duration':duration,'bytes':size,'video_only':True,'segments':timeline}
(QA/'edit-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print('Ready:',duration,'seconds;',size,'bytes; video only; decode passed',flush=True)
