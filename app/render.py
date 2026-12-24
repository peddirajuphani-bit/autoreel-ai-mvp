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

def make_gradient(path, color):
    """Vertical two-tone gradient fallback — always available, no network."""
    from PIL import Image
    base=f"#{color[2:]}"
    top=Image.new("RGB",(1080,1920),"#000000")
    bot=Image.new("RGB",(1080,1920),base)
    mask=Image.new("L",(1080,1920))
    mask.putdata([int(255*y/1920) for y in range(1920) for _ in range(1080)])
    Image.composite(bot,top,mask).save(path)

def make_card(path, headline, color, bg=None, logo=None):
    from PIL import Image, ImageDraw, ImageFont
    if bg and Path(bg).exists():
        img=Image.open(bg).convert("RGB").resize((1080,1920))
        dim=Image.new("RGB",(1080,1920),"#000000")
        img=Image.blend(img,dim,0.35)          # darken for readability
    else:
        make_gradient(path,color)
        img=Image.open(path).convert("RGB")
    d=ImageDraw.Draw(img)
    if logo and Path(logo).exists():
        try:
            lg=Image.open(logo).convert("RGBA"); lg.thumbnail((200,200))
            img.paste(lg,(1080-lg.width-40,40),lg)
        except Exception: pass
    font=ImageFont.truetype(find_font(),100 if settings.movie_style else 72)
    lines=wrap_text(d,title_text(headline),font,880)
    heights=[d.textbbox((0,0),l,font=font)[3]-d.textbbox((0,0),l,font=font)[1] for l in lines]
    total=sum(heights)+18*(len(lines)-1)
    y=(1920-total)/2
    for line,h in zip(lines,heights):
        w=d.textbbox((0,0),line,font=font)[2]
        d.text(((1080-w)/2,y),line,font=font,fill="white",stroke_width=2,stroke_fill="black")
        y+=h+18
    img.save(path)

def gen_backgrounds(reel, profile, td, count=3):
    """Try AI-generated cinematic wallpapers (Pollinations, free); gradient fallback."""
    import httpx, urllib.parse, random
    topic=(reel.topic or reel.user_prompt or "")[:80]
    theme={"Education":"modern learning, technology","Business":"modern office, growth, success",
           "Comedy":"colorful fun vibe","Fitness":"gym, energy, sweat, motion",
           "Food":"delicious food photography","Lifestyle":"inspiring daily life"}.get(reel.genre or "","inspiring modern vibe")
    bgs=[]
    if settings.ai_backgrounds:
        with httpx.Client(timeout=90,follow_redirects=True) as c:
            for i in range(count):
                seed=random.randint(1,999999)
                prompt=urllib.parse.quote(f"cinematic vertical wallpaper, {topic or theme}, {theme}, dramatic lighting, energetic, photorealistic, high detail, no text, 9:16")
                p=Path(td)/f"bg{i}.jpg"
                try:
                    r=c.get(f"https://image.pollinations.ai/prompt/{prompt}?width=1080&height=1920&nologo=true&seed={seed}")
                    if r.status_code==200 and len(r.content)>20000 and (r.headers.get("content-type","").startswith("image") or r.content[:4] in (b"\xff\xd8\xff\xe0",b"\xff\xd8\xff\xe1",b"\x89PNG")):
                        p.write_bytes(r.content); bgs.append(p)
                except Exception: pass
    while len(bgs)<count:                     # gradient fallback keeps the look consistent
        g=Path(td)/f"bg{len(bgs)}.png"
        make_gradient(g,_COLORS[(len(bgs)+int(reel.id or 0))%len(_COLORS)])
        bgs.append(g)
    return bgs

def logo_path_for(profile):
    if not profile or not getattr(profile,"logo_path",None): return None
    p=Path(profile.logo_path)
    return p if p.exists() else None

def render_scene_fallback(i, s, td, color_offset=0, bg=None, logo=None):
    card=Path(td)/f"card{i}.png"
    make_card(card,s.headline,_COLORS[(i+color_offset)%len(_COLORS)],bg=bg,logo=logo)
    clip=Path(td)/f"s{i}.mp4"
    vf=f"{_kenburns(i)},{fade_vf(s.duration)}"
    cmd=[ffmpeg_exe(),"-y","-loop","1","-framerate","30","-i",str(card),
         "-t",str(s.duration),"-vf",vf,"-c:v","libx264","-pix_fmt","yuv420p",str(clip)]
    subprocess.run(cmd,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    return clip

def _kenburns(i):
    """Alternate zoom-in / zoom-out motion per scene for an energetic feel."""
    if i % 2 == 0:
        z="min(1+0.0015*on,1.18)"
    else:
        z="max(1.18-0.0015*on,1.0)"
    return f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=1080x1920:fps=30"

def render(reel, profile=None):
    outdir = Path(settings.storage_dir); outdir.mkdir(parents=True, exist_ok=True)
    target = outdir / f"reel-{reel.id}.mp4"
    with tempfile.TemporaryDirectory() as td:
        clips=[]
        use_drawtext=has_drawtext()
        bgs=[]
        logo=None
        try:
            bgs=gen_backgrounds(reel,profile,td)
            logo=logo_path_for(profile)
        except Exception:
            bgs=[]
        for i,s in enumerate(reel.scenes):
            clip=Path(td)/f"s{i}.mp4"
            bg=bgs[i%len(bgs)] if bgs else None
            if use_drawtext and bg:
                htext=title_text(s.headline)
                fontsize=100 if settings.movie_style else 72
                text=(f"drawtext=fontfile={esc_fp(find_font())}:"
                      f"text='{esc(htext)}':fontcolor=white:fontsize={fontsize}:line_spacing=18:"
                      f"x=(w-text_w)/2:y=(h-text_h)/2:box=1:boxcolor=black@0.25:boxborderw=45")
                if logo:
                    fc=(f"[0:v]{_kenburns(i)},drawbox=c=black@0.30:t=fill[v0];"
                        f"[1:v]scale=180:-1[lg];"
                        f"[v0][lg]overlay=W-w-40:40,{text},{fade_vf(s.duration)}[v]")
                    cmd=[ffmpeg_exe(),"-y","-loop","1","-framerate","30","-i",str(bg),
                         "-loop","1","-i",str(logo),
                         "-t",str(s.duration),"-filter_complex",fc,"-map","[v]",
                         "-r","30","-c:v","libx264","-pix_fmt","yuv420p",str(clip)]
                else:
                    fc=(f"[0:v]{_kenburns(i)},drawbox=c=black@0.30:t=fill,"
                        f"{text},{fade_vf(s.duration)}[v]")
                    cmd=[ffmpeg_exe(),"-y","-loop","1","-framerate","30","-i",str(bg),
                         "-t",str(s.duration),"-filter_complex",fc,"-map","[v]",
                         "-r","30","-c:v","libx264","-pix_fmt","yuv420p",str(clip)]
                try:
                    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except subprocess.CalledProcessError:
                    clip=render_scene_fallback(i,s,td,int(reel.id or 0),bg=bg,logo=logo)
            else:
                clip=render_scene_fallback(i,s,td,int(reel.id or 0),bg=bg,logo=logo)
            clips.append(clip)
        concat=Path(td)/"list.txt"
        concat.write_text("".join(f"file '{p}'\n" for p in clips))
        subprocess.run([ffmpeg_exe(),"-y","-f","concat","-safe","0","-i",str(concat),"-c","copy",str(target)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return str(target)


# ============ voiceover + background music ============

VOICE_BY_LANG = {
    "hindi":"hi-IN-SwaraNeural", "telugu":"te-IN-ShrutiNeural", "tamil":"ta-IN-PallaviNeural",
    "kannada":"kn-SapnaNeural", "malayalam":"ml-IN-SobhanaNeural", "bengali":"bn-IN-TanishaaNeural",
    "marathi":"mr-IN-AarohiNeural", "gujarati":"gu-IN-DhwaniNeural", "punjabi":"pa-IN-NeerjaNeural",
    "spanish":"es-ES-ElviraNeural", "french":"fr-FR-DeniseNeural", "german":"de-DE-KatjaNeural",
    "arabic":"ar-SA-ZariyahNeural", "japanese":"ja-JP-NanamiNeural", "korean":"ko-KR-SunHiNeural",
    "chinese":"zh-CN-XiaoxiaoNeural", "portuguese":"pt-BR-FranciscaNeural", "italian":"it-IT-ElsaNeural",
    "russian":"ru-RU-SvetlanaNeural", "turkish":"tr-TR-EmelNeural", "indonesian":"id-ID-GadisNeural",
    "american":"en-US-AriaNeural", "british":"en-GB-SoniaNeural",
}

def voice_for_language(language):
    if not language: return settings.tts_voice
    low=str(language).lower()
    for k,v in VOICE_BY_LANG.items():
        if k in low: return v
    if "english" in low: return settings.tts_voice
    return settings.tts_voice

def make_voiceover(text, out_path, voice=None):
    """Generate TTS narration with edge-tts (free, no API key). Returns True on success."""
    import sys
    if not text or not str(text).strip(): return False
    try:
        r=subprocess.run([sys.executable,"-m","edge_tts","--voice",voice or settings.tts_voice,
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

def finalize(r, language=None):
    """Attach voiceover + music to a rendered (silent) reel. Returns True if audio was added."""
    import os
    if not r.video_path: return False
    src=Path(r.video_path)
    if not src.exists(): return False
    text=(r.script or "").strip() or " ".join((s.voiceover_text or "") for s in r.scenes).strip()
    voice_tmp=None
    if settings.voiceover_enabled and text:
        voice_tmp=src.parent/f"voice-{r.id}.mp3"
        if not make_voiceover(text,voice_tmp,voice=voice_for_language(language)): voice_tmp=None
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
