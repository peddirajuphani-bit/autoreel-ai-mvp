import subprocess
from pathlib import Path
from app.render import ffmpeg_exe, add_audio


def _make_media(tmp_path):
    video = tmp_path / "video.mp4"
    voice = tmp_path / "voice.mp3"
    music = tmp_path / "music.mp3"
    subprocess.run([ffmpeg_exe(), "-y", "-f", "lavfi", "-i", "color=c=red:s=320x180:d=4",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)], capture_output=True, check=True)
    subprocess.run([ffmpeg_exe(), "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
                    "-c:a", "libmp3lame", str(voice)], capture_output=True, check=True)
    subprocess.run([ffmpeg_exe(), "-y", "-f", "lavfi", "-i", "sine=frequency=220:duration=2",
                    "-c:a", "libmp3lame", str(music)], capture_output=True, check=True)
    return video, voice, music


def test_add_audio_voice_and_music(tmp_path):
    video, voice, music = _make_media(tmp_path)
    out = tmp_path / "out.mp4"
    assert add_audio(video, voice, music, out, 4.0)
    assert out.stat().st_size > 1000
    r = subprocess.run([ffmpeg_exe(), "-v", "error", "-i", str(out), "-f", "null", "-"], capture_output=True)
    assert r.returncode == 0


def test_add_audio_voice_only(tmp_path):
    video, voice, _ = _make_media(tmp_path)
    out = tmp_path / "out2.mp4"
    assert add_audio(video, voice, None, out, 4.0)
    assert out.stat().st_size > 1000


def test_add_audio_nothing(tmp_path):
    video, _, _ = _make_media(tmp_path)
    out = tmp_path / "out3.mp4"
    assert not add_audio(video, None, None, out, 4.0)
    assert not out.exists()
