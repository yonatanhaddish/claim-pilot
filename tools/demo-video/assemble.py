"""Turn recorded screencast frames into an MP4 (and optionally a GIF clip).

Usage: python assemble.py <out_dir> <mp4_path> [gif_path gif_from_mark gif_to_mark]
Frames arrive only when the screen changes, so each frame is shown until the
next one's timestamp (ffmpeg concat demuxer with per-frame durations).
"""

import json
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg

FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
out = Path(sys.argv[1]).resolve()
mp4 = Path(sys.argv[2])
meta = json.loads((out / "frames.json").read_text())
frames, end, marks = meta["frames"], meta["end"], meta["marks"]


def concat_file(t_from: float, t_to: float, name: str) -> Path:
    lines = []
    chosen = [(t, f) for i, (t, f) in enumerate(frames)
              if t < t_to and (i + 1 == len(frames) or frames[i + 1][0] > t_from)]
    for i, (t, f) in enumerate(chosen):
        start = max(t, t_from)
        stop = min(chosen[i + 1][0] if i + 1 < len(chosen) else t_to, t_to)
        if stop - start <= 0:
            continue
        lines.append(f"file '{(out / 'frames' / f).as_posix()}'\nduration {stop - start:.4f}")
    lines.append(f"file '{(out / 'frames' / chosen[-1][1]).as_posix()}'")  # concat needs the last file twice
    path = out / name
    path.write_text("\n".join(lines) + "\n")
    return path


def run(args: list[str]) -> None:
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", *args], check=True)


# full video
lst = concat_file(meta["start"], end, "all.txt")
run(["-f", "concat", "-safe", "0", "-i", str(lst), "-vf", "fps=30,format=yuv420p",
     "-c:v", "libx264", "-crf", "22", "-preset", "slow", "-movflags", "+faststart", str(mp4)])
print("mp4", mp4, f"{mp4.stat().st_size / 1e6:.1f} MB", f"{end - meta['start']:.1f} s")

# GIF clip between two scene marks
if len(sys.argv) >= 6:
    gif, a, b = Path(sys.argv[3]), sys.argv[4], sys.argv[5]
    t_to = marks[b] if b in marks else end
    lst = concat_file(marks[a], t_to, "gif.txt")
    vf = "fps=10,scale=900:-1:flags=lanczos,split[s0][s1];[s0]palettegen=max_colors=128:stats_mode=diff[p];[s1][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle"
    run(["-f", "concat", "-safe", "0", "-i", str(lst), "-vf", vf, "-loop", "0", str(gif)])
    print("gif", gif, f"{gif.stat().st_size / 1e6:.1f} MB", f"{t_to - marks[a]:.1f} s")

# one still per scene, to review
for name, t in marks.items():
    i = max(0, max((k for k, (ft, _) in enumerate(frames) if ft <= t + 2.5), default=0))
    run(["-i", str(out / "frames" / frames[i][1]), str(out / f"still_{name}.png")])
