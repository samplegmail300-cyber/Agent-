"""100% free daily agent: Gemini script -> edge-tts voice -> Pexels clips -> ffmpeg -> YouTube."""
import asyncio, json, os, pathlib, random, subprocess, time, requests
import edge_tts
from music import make_music
from google import genai
from google.genai import types
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

NICHE = os.environ.get("CHANNEL_NICHE") or "interesting and surprising facts"
LANGUAGE = os.environ.get("LANGUAGE") or "Urdu"
VOICE = os.environ.get("VOICE") or "ur-PK-AsadNeural"  # ur-PK-UzmaNeural, en-US-GuyNeural, hi-IN-MadhurNeural
PRIVACY = os.environ.get("PRIVACY") or "private"  # private / unlisted / public
TEXT_MODEL = os.environ.get("TEXT_MODEL") or "gemini-3.5-flash-lite"
UPLOAD_MODE = os.environ.get("UPLOAD_MODE") or "appscript"  # appscript (permanent, no token expiry) or api
MUSIC = (os.environ.get("MUSIC") or "on").lower() != "off"
MUSIC_VOLUME = os.environ.get("MUSIC_VOLUME") or "0.17"
HISTORY = pathlib.Path("history.json")
W = pathlib.Path("work")
W.mkdir(exist_ok=True)

GEMINI_KEY = os.environ.get("GEMINI_API_KEY")
GROQ_KEY = os.environ.get("GROQ_API_KEY")
client = genai.Client(api_key=GEMINI_KEY) if GEMINI_KEY else None


def sh(*cmd):
    subprocess.run(cmd, check=True, capture_output=True)


def load_history():
    return json.loads(HISTORY.read_text()) if HISTORY.exists() else []


def make_idea(history):
    prompt = f"""You run a YouTube Shorts channel about: {NICHE}.
Language of narration/title/description: {LANGUAGE}.
Already made (do NOT repeat): {history[-40:]}
Return JSON with keys:
- title: catchy, max 80 chars, in {LANGUAGE}
- description: 2-3 lines in {LANGUAGE} plus hashtags including #Shorts
- tags: list of 8 strings
- narration: a 40-second spoken script (about 90-110 words) in {LANGUAGE}, strong hook in the first sentence, plain text only, no emojis or stage directions
- search_terms: list of 6 short ENGLISH keywords (1-2 words) for stock footage that matches the story"""
    last = None
    if client:
        for attempt in range(4):  # Gemini 5xx / overload is usually temporary
            try:
                r = client.models.generate_content(
                    model=TEXT_MODEL,
                    contents=prompt,
                    config=types.GenerateContentConfig(response_mime_type="application/json"),
                )
                return json.loads(r.text)
            except Exception as e:
                last = e
                print(f"Gemini attempt {attempt + 1} failed: {e}")
                time.sleep(20 * (attempt + 1))
    if not GROQ_KEY:
        raise last or RuntimeError("GEMINI_API_KEY ya GROQ_API_KEY set karein")
    print("Falling back to Groq")
    r = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {GROQ_KEY}"},
        json={
            "model": os.environ.get("GROQ_MODEL") or "llama-3.3-70b-versatile",
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"},
        },
        timeout=120,
    )
    r.raise_for_status()
    return json.loads(r.json()["choices"][0]["message"]["content"])


def make_voice(text):
    path = W / "voice.mp3"
    asyncio.run(edge_tts.Communicate(text, VOICE).save(str(path)))
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(path)],
        check=True, capture_output=True, text=True,
    )
    return path, float(out.stdout.strip())


def fetch_clips(terms, n):
    if os.environ.get("PEXELS_API_KEY"):
        return fetch_clips_pexels(terms, n)
    if os.environ.get("PIXABAY_API_KEY"):
        return fetch_clips_pixabay(terms, n)
    raise RuntimeError("PEXELS_API_KEY ya PIXABAY_API_KEY set karein")


def fetch_clips_pixabay(terms, n):
    paths, seen = [], set()
    for term in terms:
        if len(paths) >= n:
            break
        r = requests.get(
            "https://pixabay.com/api/videos/", timeout=60,
            params={"key": os.environ["PIXABAY_API_KEY"], "q": term, "per_page": 15},
        )
        r.raise_for_status()
        hits = [h for h in r.json().get("hits", []) if h["id"] not in seen]
        if not hits:
            continue
        h = random.choice(hits)
        seen.add(h["id"])
        v = h["videos"].get("medium") or h["videos"].get("small") or h["videos"]["tiny"]
        p = W / f"clip{len(paths)}.mp4"
        p.write_bytes(requests.get(v["url"], timeout=120).content)
        paths.append(p)
    if not paths:
        raise RuntimeError("Pixabay se koi clip nahi mili")
    return paths


def fetch_clips_pexels(terms, n):
    headers = {"Authorization": os.environ["PEXELS_API_KEY"]}
    paths, seen = [], set()
    for term in terms:
        if len(paths) >= n:
            break
        r = requests.get(
            "https://api.pexels.com/videos/search", headers=headers, timeout=60,
            params={"query": term, "orientation": "portrait", "per_page": 8},
        )
        r.raise_for_status()
        vids = [v for v in r.json().get("videos", []) if v["id"] not in seen]
        if not vids:
            continue
        v = random.choice(vids)
        seen.add(v["id"])
        files = sorted(v["video_files"], key=lambda f: abs((f.get("height") or 0) - 1920))
        data = requests.get(files[0]["link"], timeout=120).content
        p = W / f"clip{len(paths)}.mp4"
        p.write_bytes(data)
        paths.append(p)
    if not paths:
        raise RuntimeError("Pexels se koi clip nahi mili")
    return paths


def assemble(clips, audio, duration, out="video.mp4"):
    seg = duration / len(clips) + 0.3
    segs = []
    for i, c in enumerate(clips):
        s = W / f"seg{i}.mp4"
        sh("ffmpeg", "-y", "-stream_loop", "-1", "-i", str(c), "-t", f"{seg:.2f}",
           "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,setsar=1",
           "-an", "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(s))
        segs.append(s)
    lst = W / "list.txt"
    lst.write_text("".join(f"file '{s.name}'\n" for s in segs))
    if MUSIC:
        music = W / "music.wav"
        mood = make_music(duration + 1.0, music)
        print("Music mood:", mood)
        voice_n = W / "voice_n.wav"
        sh("ffmpeg", "-y", "-i", str(audio), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
           "-ar", "44100", "-ac", "1", str(voice_n))
        audio = voice_n
        fc = (f"[1:a]asplit=2[v][vs];"
              f"[2:a]volume={MUSIC_VOLUME}[m0];"
              f"[m0][vs]sidechaincompress=threshold=0.04:ratio=6:attack=30:release=500[m];"
              f"[v][m]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]")
        sh("ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(audio),
           "-i", str(music), "-filter_complex", fc, "-map", "0:v", "-map", "[a]",
           "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", out)
    else:
        sh("ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-i", str(audio),
           "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-shortest", out)
    return out


def upload(path, idea):
    creds = Credentials(
        None,
        refresh_token=os.environ["YT_REFRESH_TOKEN"],
        client_id=os.environ["YT_CLIENT_ID"],
        client_secret=os.environ["YT_CLIENT_SECRET"],
        token_uri="https://oauth2.googleapis.com/token",
    )
    yt = build("youtube", "v3", credentials=creds)
    body = {
        "snippet": {
            "title": idea["title"][:100],
            "description": idea["description"] + "\n\nStock footage: Pexels",
            "tags": idea["tags"],
            "categoryId": "27",
        },
        "status": {"privacyStatus": PRIVACY, "selfDeclaredMadeForKids": False},
    }
    req = yt.videos().insert(
        part="snippet,status", body=body,
        media_body=MediaFileUpload(path, mimetype="video/mp4", resumable=True),
    )
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    return resp["id"]


def publish_for_appscript(path, idea):
    """Save video + metadata for the Release step; Apps Script uploads it to YouTube."""
    import datetime, shutil
    out = pathlib.Path("latest")
    out.mkdir(exist_ok=True)
    shutil.copy(path, out / "video.mp4")
    meta = {
        "id": datetime.datetime.utcnow().strftime("%Y%m%d-%H%M%S"),
        "title": idea["title"][:100],
        "description": idea["description"] + "\n\nStock footage: Pixabay/Pexels",
        "tags": idea["tags"],
    }
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    print("Saved for Apps Script:", meta["id"])


if __name__ == "__main__":
    history = load_history()
    idea = make_idea(history)
    print("Idea:", idea["title"])
    audio, dur = make_voice(idea["narration"])
    clips = fetch_clips(idea["search_terms"], 6)
    video = assemble(clips, audio, dur)
    if UPLOAD_MODE == "api":
        vid_id = upload(video, idea)
        print("Uploaded: https://youtube.com/watch?v=" + vid_id)
    else:
        publish_for_appscript(video, idea)
    history.append(idea["title"])
    HISTORY.write_text(json.dumps(history, ensure_ascii=False, indent=1))
