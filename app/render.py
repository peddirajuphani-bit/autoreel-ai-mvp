from pathlib import Path
import shutil, subprocess, tempfile
from .config import settings

_COLORS=["0x111827","0x172554","0x3f1d68","0x0f3d3e","0x422006","0x3f0d12","0x052e16"]

def ffmpeg_exe():
    p=shutil.which("ffmpeg")
    if p: return p
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        raise RuntimeError("FFmpeg not found. Install FFmpeg or run: pip install imageio-ffmpeg")

def has_drawtext():
    r=subprocess.run([ffmpeg_exe(),"-hide_banner","-filters"],capture_output=True,text=True)
    return " drawtext " in r.stdout

def esc(s): return s.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'").replace("%", "\\%")

CINEMATIC_FONTS = ["BebasNeue-Regular.ttf", "Anton-Regular.ttf", "Oswald-Bold.ttf", "Montserrat-ExtraBold.ttf", "ArchivoBlack-Regular.ttf"]

def find_font():
    fonts_dir = Path(__file__).resolve().parent.parent / "fonts"
    if settings.video_font:
        custom = fonts_dir / settings.video_font
        if custom.exists(): return str(custom)
    for name in CINEMATIC_FONTS:          # prefer a downloaded movie-title font
        c = fonts_dir / name
        if c.exists(): return str(c)
    candidates = [
        fonts_dir / "DejaVuSans-Bold.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]
    for c in candidates:
        if c.exists(): return str(c)
    raise RuntimeError("No font found; place a .ttf under ./fonts/")

def title_text(text):
    """Movie-style: uppercase, cinematic fonts look best uppercase."""
    return str(text).upper() if settings.movie_style else str(text)

def esc_fp(p): return p.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")

def wrap_text(draw, text, font, max_width):
    lines=[]
    for word in text.split():
        if not lines: lines.append(word); continue
        trial=" ".join([lines[-1],word])
        if draw.textlength(trial,font=font)<=max_width: lines[-1]=trial
        else: lines.append(word)
    return lines

def fade_vf(duration):
    return f"fade=t=in:st=0:d=0.35,fade=t=out:st={max(0.1,duration-0.35):.2f}:d=0.35"

def make_card(path, headline, color):
    from PIL import Image, ImageDraw, ImageFont
    hexcolor=f"#{color[2:]}"
    img=Image.new("RGB",(1080,1920),hexcolor)
    d=ImageDraw.Draw(img)
    font=ImageFont.truetype(find_font(),100 if settings.movie_style else 72)
    lines=wrap_text(d,title_text(headline),font,880)
    heights=[d.textbbox((0,0),l,font=font)[3]-d.textbbox((0,0),l,font=font)[1] for l in lines]
    total=sum(heights)+18*(len(lines)-1)
    y=(1920-total)/2
    for line,h in zip(lines,heights):
        w=d.textbbox((0,0),line,font=font)[2]
        d.text(((1080-w)/2,y),line,font=font,fill="white")
        y+=h+18
    img.save(path)

def render_scene_fallback(i, s, td, color_offset=0):
    card=Path(td)/f"card{i}.png"
    make_card(card,s.headline,_COLORS[(i+color_offset)%len(_COLORS)])
    clip=Path(td)/f"s{i}.mp4"
    vf=fade_vf(s.duration)
    cmd=[ffmpeg_exe(),"-y","-loop","1","-framerate","30","-i",str(card),
         "-t",str(s.duration),"-vf",vf,"-c:v","libx264","-pix_fmt","yuv420p",str(clip)]
    subprocess.run(cmd,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    return clip

def render(reel):
    outdir = Path(settings.storage_dir); outdir.mkdir(parents=True, exist_ok=True)
    target = outdir / f"reel-{reel.id}.mp4"
    with tempfile.TemporaryDirectory() as td:
        clips=[]
        use_drawtext=has_drawtext()
        for i,s in enumerate(reel.scenes):
            clip=Path(td)/f"s{i}.mp4"
            if use_drawtext:
                color=_COLORS[(i+int(reel.id or 0))%len(_COLORS)]
                htext=title_text(s.headline)
                fontsize=100 if settings.movie_style else 72
                vf=(f"drawtext=fontfile={esc_fp(find_font())}:"
                    f"text='{esc(htext)}':fontcolor=white:fontsize={fontsize}:line_spacing=18:"
                    f"x=(w-text_w)/2:y=(h-text_h)/2:box=1:boxcolor=black@0.25:boxborderw=45,"
                    f"{fade_vf(s.duration)}")
                cmd=[ffmpeg_exe(),"-y","-f","lavfi","-i",f"color=c={color}:s=1080x1920:d={s.duration}",
                     "-vf",vf,"-r","30","-c:v","libx264","-pix_fmt","yuv420p",str(clip)]
                subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                clip=render_scene_fallback(i,s,td,int(reel.id or 0))
            clips.append(clip)
        concat=Path(td)/"list.txt"
        concat.write_text("".join(f"file '{p}'\n" for p in clips))
        subprocess.run([ffmpeg_exe(),"-y","-f","concat","-safe","0","-i",str(concat),"-c","copy",str(target)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return str(target)


# ============ voiceover + background music ============

def make_voiceover(text, out_path):
    """Generate TTS narration with edge-tts (free, no API key). Returns True on success."""
    import sys
    if not text or not str(text).strip(): return False
    try:
        r=subprocess.run([sys.executable,"-m","edge_tts","--voice",settings.tts_voice,
                          "--text",str(text)[:4000],"--write-media",str(out_path)],
                         capture_output=True,timeout=180)
        ok=r.returncode==0 and Path(out_path).exists() and Path(out_path).stat().st_size>1000
        return ok
    except Exception:
        return False

def find_music():
    """Pick a random track from the music folder (mp3/wav/m4a), if any."""
    import random
    d=Path(settings.music_dir)
    if not d.exists(): return None
    files=sorted(list(d.glob("*.mp3"))+list(d.glob("*.wav"))+list(d.glob("*.m4a")))
    return random.choice(files) if files else None

def add_audio(video, voice, music, out, duration):
    """Mix voiceover (priority) and looped background music onto a silent video."""
    d=f"{float(duration):.2f}"
    fade_st=f"{max(0.0,float(duration)-1.5):.2f}"
    inputs=["-i",str(video)]
    parts=[]; idx=1
    if voice:
        inputs+=["-i",str(voice)]
        parts.append(f"[{idx}:a]apad=whole_dur={d}[va]"); idx+=1
    if music:
        inputs+=["-stream_loop","-1","-i",str(music)]
        parts.append(f"[{idx}:a]volume={settings.music_volume},atrim=0:{d},afade=t=out:st={fade_st}:d=1.5[ma]")
    if voice and music:
        fc=";".join(parts)+";[va][ma]amix=inputs=2:duration=first:normalize=0[aout]"
    elif voice:
        fc=";".join(parts)+";[va]anull[aout]"
    elif music:
        fc=";".join(parts)+";[ma]anull[aout]"
    else:
        return False
    def run(f):
        return subprocess.run([ffmpeg_exe(),"-y",*inputs,"-filter_complex",f,
                               "-map","0:v","-map","[aout]","-c:v","copy","-c:a","aac","-shortest",str(out)],
                              capture_output=True)
    r=run(fc)
    if r.returncode!=0 and voice and music:
        # older ffmpeg builds lack normalize= — retry with plain amix
        base=";".join(p.replace(",normalize=0","") for p in parts)
        run(base+";[va][ma]amix=inputs=2:duration=first[aout]")
    return Path(out).exists() and Path(out).stat().st_size>0

def finalize(r):
    """Attach voiceover + music to a rendered (silent) reel. Returns True if audio was added."""
    import os
    if not r.video_path: return False
    src=Path(r.video_path)
    if not src.exists(): return False
    text=(r.script or "").strip() or " ".join((s.voiceover_text or "") for s in r.scenes).strip()
    voice_tmp=None
    if settings.voiceover_enabled and text:
        voice_tmp=src.parent/f"voice-{r.id}.mp3"
        if not make_voiceover(text,voice_tmp): voice_tmp=None
    music=find_music() if settings.music_enabled else None
    if not voice_tmp and not music:
        if voice_tmp: voice_tmp.unlink(missing_ok=True)
        return False
    dur=sum(s.duration for s in r.scenes) or r.duration or 30
    out=src.parent/f"reel-{r.id}-av.mp4"
    ok=add_audio(src,voice_tmp,music,out,float(dur))
    if voice_tmp: voice_tmp.unlink(missing_ok=True)
    if ok:
        os.replace(out,src)  # replace silent video with the audio version
        return True
    out.unlink(missing_ok=True)
    return False
