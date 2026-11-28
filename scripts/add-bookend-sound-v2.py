"""Original ambient technology sound design; no sampled instruments or music."""
from array import array
import json
import math
from pathlib import Path
import random
import struct
import subprocess
import wave

ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/'presentation/video-bookends'
FF=ROOT/'local-data/pitch-tools/ffmpeg.exe'
SR=48000
TAU=2*math.pi

def render(mode,duration):
    count=int(SR*duration)
    l=array('d',[0])*count;r=array('d',[0])*count
    rng=random.Random(171 if mode=='intro' else 172)
    def pad(start,length,pitches,volume):
        for j,midi in enumerate(pitches):
            freq=440*2**((midi-69)/12);phase=j*.78
            pan=(j/(len(pitches)-1)-.5)*1.3
            lg=math.sqrt((1-pan)/2);rg=math.sqrt((1+pan)/2)
            for i in range(int(start*SR),min(count,int((start+length)*SR))):
                t=i/SR-start
                attack=1-math.exp(-t/.24)
                tail=min(1,max(0,(length-t)/1.3))**1.5
                env=attack*tail*math.exp(-t/4.5)
                # Smooth, detuned analog-style partials; no struck/bell envelope.
                fundamental=math.sin(TAU*freq*t+phase)
                unison=math.sin(TAU*freq*1.003*t+phase+.2)
                upper=.19*math.sin(TAU*freq*2*t+phase)*(.7+.3*math.sin(t*1.1))
                third=.06*math.sin(TAU*freq*3*t+phase)
                value=(.55*fundamental+.32*unison+upper+third)*env*volume
                l[i]+=value*lg;r[i]+=value*rg
    if mode=='intro':
        pad(.35,5.9,[48,55,59,62,64],.105)
        pad(2.7,3.9,[55,60,64,71,74],.035)
    else:
        pad(.08,3.85,[48,55,59,64,67],.095)
    # Airy stereo reveal, gently filtered, without a recognisable instrument.
    lowl=lowr=fastl=fastr=0.0
    for i in range(count):
        t=i/SR
        end=1.25 if mode=='intro' else 1.0
        if t<end:
            x=t/end;env=math.sin(math.pi*x)**2
            cutoff=450+3500*x*x
            alpha=1-math.exp(-TAU*cutoff/SR)
            nl=rng.uniform(-1,1);nr=rng.uniform(-1,1)
            lowl+=alpha*(nl-lowl);lowr+=alpha*(nr-lowr)
            fastl+=.02*(lowl-fastl);fastr+=.02*(lowr-fastr)
            l[i]+=(lowl-fastl)*env*(.09 if mode=='intro' else .04)
            r[i]+=(lowr-fastr)*env*(.09 if mode=='intro' else .04)
        hit=.78 if mode=='intro' else .32
        if hit<=t<hit+.9:
            u=t-hit
            # A rounded low-frequency logo accent, restrained rather than a kick.
            phase=TAU*(62*u+5*(1-math.exp(-u*14)))
            pulse=math.sin(phase)*(1-math.exp(-u/.015))*math.exp(-u/0.18)*.11
            l[i]+=pulse*.707;r[i]+=pulse*.707
    # Small stereo light sweeps align with the three illustrated capability cards.
    if mode=='intro':
        for event,pan in [(2.04,-.45),(2.44,0),(2.84,.45)]:
            smooth=0
            for i in range(int(event*SR),min(count,int((event+.18)*SR))):
                u=i/SR-event
                smooth=.84*smooth+.16*rng.uniform(-1,1)
                env=math.sin(math.pi*u/.18)**2
                v=smooth*env*.024
                l[i]+=v*math.sqrt((1-pan)/2);r[i]+=v*math.sqrt((1+pan)/2)
    # Diffuse stereo tail; no rhythmic melody or MIDI-style instrument patch.
    dryl=array('d',l);dryr=array('d',r)
    for delay,gain in [(.073,.16),(.131,.12),(.211,.10),(.307,.08),(.443,.06),(.601,.045),(.811,.03)]:
        offset=int(delay*SR)
        for i in range(offset,count):
            l[i]+=dryr[i-offset]*gain;r[i]+=dryl[i-offset]*gain
    peak=max(max(abs(v) for v in l),max(abs(v) for v in r))
    pcm=bytearray(count*4)
    for i in range(count):
        fade=min(1,i/(SR*.03))*min(1,(count-1-i)/(SR*.55))
        gain=.8/max(peak,.001)*fade
        struct.pack_into('<hh',pcm,i*4,int(l[i]*gain*32767),int(r[i]*gain*32767))
    raw=OUT/f'skaya-{mode}-v2-raw.wav'
    with wave.open(str(raw),'wb') as wav:
        wav.setnchannels(2);wav.setsampwidth(2);wav.setframerate(SR);wav.writeframes(pcm)
    analysis=subprocess.run([str(FF),'-hide_banner','-i',str(raw),'-af','loudnorm=I=-18:TP=-2:LRA=8:print_format=json','-f','null','-'],capture_output=True,text=True,check=True)
    report=json.loads(analysis.stderr[analysis.stderr.rindex('{'):analysis.stderr.rindex('}')+1])
    normalise='loudnorm=I=-18:TP=-2:LRA=8:linear=true:'+':'.join(f'{key}={report[value]}' for key,value in [('measured_I','input_i'),('measured_TP','input_tp'),('measured_LRA','input_lra'),('measured_thresh','input_thresh'),('offset','target_offset')])
    audio=OUT/f'skaya-{mode}-sound-v2.wav'
    subprocess.run([str(FF),'-y','-v','error','-i',str(raw),'-af',normalise,'-ar',str(SR),'-c:a','pcm_s24le',str(audio)],check=True)
    raw.unlink()
    video=OUT/f'skaya-{mode}-with-sound-v2-1080p.mp4'
    subprocess.run([str(FF),'-y','-v','error','-i',str(OUT/f'skaya-{mode}-1080p.mp4'),'-i',str(audio),'-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','256k','-ar',str(SR),'-t',str(duration),'-movflags','+faststart',str(video)],check=True)
    print('Created:',video.name)

render('intro',7)
render('outro',4)
