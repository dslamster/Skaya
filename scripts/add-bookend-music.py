"""Compose original soft keyboard motifs; no recordings or external music assets."""
from array import array
import math
from pathlib import Path
import random
import struct
import subprocess
import wave

ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/'presentation/video-bookends'
FFMPEG=ROOT/'local-data/pitch-tools/ffmpeg.exe'
SR=48000
TAU=2*math.pi

def hz(midi): return 440*2**((midi-69)/12)

def compose(mode,seconds):
    n=int(SR*seconds)
    left=array('d',[0])*n; right=array('d',[0])*n
    def note(start,midi,duration,volume,pan=0,pad=False):
        begin=int(start*SR); end=min(n,begin+int(duration*SR))
        freq=hz(midi)
        lp=math.sqrt((1-pan)/2);rp=math.sqrt((1+pan)/2)
        for i in range(begin,end):
            t=(i-begin)/SR
            release=min(1,max(0,(duration-t)/(.7 if pad else .32)))
            if pad:
                env=(1-math.exp(-t/0.3))*math.exp(-t/3.5)*release
                val=(math.sin(TAU*freq*t)+.22*math.sin(TAU*freq*2*t)+.16*math.sin(TAU*(freq*1.002)*t))*.55
            else:
                env=(1-math.exp(-t/.009))*math.exp(-t/1.05)*release
                val=(math.sin(TAU*freq*t+.7*math.exp(-t/0.12)*math.sin(TAU*freq*2*t))+.17*math.sin(TAU*freq*2*t)*math.exp(-t/.35)+.07*math.sin(TAU*freq*3*t)*math.exp(-t/.18))*.7
            value=val*env*volume
            left[i]+=value*lp;right[i]+=value*rp
    if mode=='intro':
        # D major: warm opening, a rising motif, then a quiet settled ending.
        for start,chord,dur,amp in [(0.12,[50,57,61,66],3,.075),(2.05,[43,55,59,66],3,.055),(4.1,[50,57,62,66],2.85,.07)]:
            for j,pitch in enumerate(chord):note(start+j*.035,pitch,dur,amp,(j-1.5)*.26,True)
        notes=[(.68,74,.23),(.99,78,.20),(1.30,81,.22),(1.94,83,.18),(2.56,81,.18),(3.18,78,.18),(3.80,76,.14),(4.42,81,.16),(4.74,86,.14)]
        for i,(start,pitch,amp) in enumerate(notes):note(start,pitch,min(2.15,seconds-start),amp,(-.18 if i%2 else .18))
    else:
        for j,pitch in enumerate([50,57,61,66]):note(.12+j*.04,pitch,3.8,.065,(j-1.5)*.26,True)
        for i,(start,pitch,amp) in enumerate([(.25,81,.18),(.88,78,.17),(1.50,76,.13),(2.12,74,.18)]):note(start,pitch,seconds-start,amp,(-.15 if i%2 else .15))
    # Low-level filtered air accompanies only the first reveal, with no impact hit.
    rng=random.Random(94 if mode=='intro' else 95);filtered=0
    for i in range(min(n,int(.95*SR))):
        t=i/SR;filtered=.93*filtered+.07*rng.uniform(-1,1)
        air=filtered*math.sin(math.pi*t/.95)**2*(.022 if mode=='intro' else .009)
        left[i]+=air;right[i]+=air
    # Short, sparse stereo reflections preserve the clarity of the melody.
    dryl=array('d',left);dryr=array('d',right)
    for delay,gain in [(.127,.17),(.251,.12),(.409,.08),(.617,.05)]:
        offset=int(delay*SR)
        for i in range(offset,n):
            left[i]+=dryr[i-offset]*gain;right[i]+=dryl[i-offset]*gain
    peak=max(max(abs(x) for x in left),max(abs(x) for x in right))
    gain=.72/max(peak,.001)
    pcm=bytearray(n*4)
    for i in range(n):
        fadein=min(1,i/(SR*.025));fadeout=min(1,(n-1-i)/(SR*.35));gainnow=gain*fadein*fadeout
        struct.pack_into('<hh',pcm,i*4,int(max(-1,min(1,left[i]*gainnow))*32767),int(max(-1,min(1,right[i]*gainnow))*32767))
    raw=OUT/f'skaya-{mode}-music-raw.wav'
    with wave.open(str(raw),'wb') as wav:
        wav.setnchannels(2);wav.setsampwidth(2);wav.setframerate(SR);wav.writeframes(pcm)
    soundtrack=OUT/f'skaya-{mode}-music.wav'
    subprocess.run([str(FFMPEG),'-y','-v','error','-i',str(raw),'-af','loudnorm=I=-19:TP=-2:LRA=7','-ar',str(SR),'-c:a','pcm_s24le',str(soundtrack)],check=True)
    raw.unlink()
    target=OUT/f'skaya-{mode}-with-sound-1080p.mp4'
    subprocess.run([str(FFMPEG),'-y','-v','error','-i',str(OUT/f'skaya-{mode}-1080p.mp4'),'-i',str(soundtrack),'-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','256k','-ar',str(SR),'-t',str(seconds),'-movflags','+faststart',str(target)],check=True)
    print('Created:',target.name,'and',soundtrack.name)

compose('intro',7)
compose('outro',4)
