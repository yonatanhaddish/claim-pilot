# Demo video tools

Makes the silent, captioned walkthrough in [docs/media/](../../docs/media/): an MP4 (about 90 s) and the README GIF.

- `story.html`: the animated scenes that aren't app screens: the title card, the phone call, the injury handoff and the closing numbers. The call is an **animation** of the real flow (text code, refusal to approve, claim number), not a recording.
- `record.py`: drives headless Chrome through the **real app** (production build) with a fake login and a mocked API serving synthetic data. Nothing reaches the live backend or Supabase. It moves a cursor, adds captions and saves screencast frames.
- `assemble.py`: turns the frames into the MP4 and a GIF clip with ffmpeg.

## Regenerate (after UI changes)

Windows, Google Chrome installed. Use a separate virtual environment; these tools aren't app dependencies.

```bash
py -m venv .venv-video
.venv-video/Scripts/python -m pip install imageio-ffmpeg pillow websockets

cd frontend && npm run build && npx next start -p 3107   # in another terminal

# API and Supabase URLs: the values in frontend/.env.local (only used to recognise requests to mock)
.venv-video/Scripts/python tools/demo-video/record.py http://localhost:3107 <NEXT_PUBLIC_API_URL> <NEXT_PUBLIC_SUPABASE_URL> tools/demo-video/story.html out/video
.venv-video/Scripts/python tools/demo-video/assemble.py out/video docs/media/claimpilot-walkthrough.mp4 docs/media/walkthrough.gif the rules
```

`the rules` picks the GIF clip: from the phone call to the start of the rule checks (the scene names are the keys of `marks` in `record.py`). Keep the GIF under about 5 MB so the README loads fast.
