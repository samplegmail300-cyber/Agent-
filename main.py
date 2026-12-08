"""Free daily Shorts agent.
Gemini script (scenes) -> fact-check pass -> per-scene voice (edge-tts) -> matching stock clips
-> animated captions + music (ffmpeg) -> upload.
"""
import asyncio, json, os, pathlib, random, re, subprocess, time, requests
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
RATE = os.environ.get("VOICE_RATE") or "+6%"
PRIVACY = os.environ.get("PRIVACY") or "private"  # private / unlisted / public
TEXT_MODEL = os.environ.get("TEXT_MODEL") or "gemini-3.5-flash-lite"
UPLOAD_MODE = os.environ.get("UPLOAD_MODE") or "appscript"  # appscript (permanent, no token expiry) or api
MUSIC = (os.environ.get("MUSIC") or "on").lower() != "off"
MUSIC_VOLUME = os.environ.get("MUSIC_VOLUME") or "0.17"
CAPTIONS = (os.environ.get("CAPTIONS") or "on").lower() != "off"
FONTS_DIR = os.environ.get("FONTS_DIR") or "/usr/share/fonts"
MODE = (os.environ.get("MODE") or "facts").lower()  # facts = daily facts channel, promo = brand advertisement
BRAND = (os.environ.get("PROMO_BRAND") or "").strip()
ABOUT = (os.environ.get("PROMO_ABOUT") or "").strip()
CTA = (os.environ.get("PROMO_CTA") or "").strip()
PROMO = MODE == "promo"
HISTORY = pathlib.Path("history_promo.json" if PROMO else "history.json")
OUT_DIR = "promo_out" if PROMO else "latest"
W = pathlib.Path("work")
W.mkdir(exist_ok=True)

GEMINI_KEY = os.environ.get("GEMINI_API_KEY")
GROQ_KEY = os.environ.get("GROQ_API_KEY")
client = genai.Client(api_key=GEMINI_KEY) if GEMINI_KEY else None


def font_name():
    if os.environ.get("FONT"):
        return os.environ["FONT"]
    lang = LANGUAGE.lower()
    if any(k in lang for k in ("urdu", "arabic", "persian", "farsi", "pashto")):
        return "Noto Naskh Arabic"
    if "hindi" in lang:
        return "Noto Sans Devanagari"
    return "Noto Sans"


def sh(*cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"{cmd[0]} failed:\n{r.stderr[-1500:]}")
    return r.stdout


def duration_of(path):
    return float(sh("ffprobe", "-v", "error", "-show_entries", "format=duration",
                    "-of", "default=nw=1:nk=1", str(path)).strip())


def load_history():
    return json.loads(HISTORY.read_text()) if HISTORY.exists() else []


# ---------------------------------------------------------------- script

FORMATS = [
    "Myth vs fact: open with a belief most people hold, then reveal what is actually true",
    "One mind-blowing number: build the whole story around a single surprising, true figure",
    "A grounded 'what would happen if' thought experiment based on real science",
    "A mini story with a twist at the very end",
    "Three quick facts about ONE subject, each better than the last",
    "A common mistake: what most people get wrong about everyday things, and the right way",
]


def llm_json(prompt):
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


def valid(idea):
    sc = idea.get("scenes")
    return (
        isinstance(idea.get("title"), str)
        and isinstance(sc, list)
        and 5 <= len(sc) <= 12
        and all(isinstance(x, dict) and x.get("text") and isinstance(x.get("keywords"), list) and x["keywords"] for x in sc)
        and isinstance(idea.get("tags"), list)
        and isinstance(idea.get("description"), str)
    )


SCHEMA = f"""Return JSON with keys:
- title: scroll-stopping, curiosity-driven, max 70 chars, in {LANGUAGE}. No clickbait lies.
- description: 2 short lines in {LANGUAGE} + a final line of 4-5 hashtags including #Shorts
- tags: list of 8 strings
- scenes: list of 7 to 9 scenes. Each scene is {{"text": ..., "keywords": [...]}}
   * text: ONE short spoken sentence (6-14 words) in {LANGUAGE}, plain text, no emojis, no stage directions
   * keywords: 3 ENGLISH stock-footage search terms for what we should SEE while that sentence is spoken.
     Use simple 1-2 word subjects that exist in stock libraries (e.g. "honey", "pyramid", "ocean waves", "octopus").
     Never use abstract words. Most specific first, the last one should be a broad safe fallback."""


def make_idea(history):
    fmt = random.choice(FORMATS)
    prompt = f"""You write viral YouTube Shorts scripts for a channel about: {NICHE}.
Language: {LANGUAGE}. Format for today's video: {fmt}.
Already made (do NOT repeat the topic): {history[-40:]}

Rules:
- Scene 1 is the HOOK: a surprising claim or a question that makes people stay. No greetings, no "welcome".
- Keep a fast rhythm; every sentence must add something new. Total spoken length about 35-45 seconds.
- The LAST scene must create a loop or invite comments (a question the viewer will want to answer).
- ONLY use well-established, verifiable facts. If you are not sure a fact is true, pick a different fact.
- Pick a topic that is VISUAL: something free stock footage can really show (animals, ocean, space, nature,
  food, weather, human body, cities, famous places, machines). Avoid topics about cleaning tips, apps,
  abstract ideas or anything that needs specific products or text on screen.
{SCHEMA}"""
    idea = None
    for _ in range(3):
        try:
            cand = llm_json(prompt)
            if valid(cand):
                idea = cand
                break
        except Exception as e:
            print("idea attempt failed:", e)
    if not idea:
        raise RuntimeError("Gemini/Groq ne sahi script nahi di")
    # second pass: fact-check + stronger hook
    try:
        check = llm_json(f"""You are a strict fact-checker and a Shorts editor.
Review this script JSON. 1) Verify every factual claim; replace anything doubtful, exaggerated or unverifiable
with a well-established fact. 2) Make scene 1 a stronger hook. 3) Keep language {LANGUAGE} and the same JSON schema.
{SCHEMA}

Script JSON:
{json.dumps(idea, ensure_ascii=False)}""")
        if valid(check):
            idea = check
            print("Fact-check pass applied")
    except Exception as e:
        print("Fact-check pass skipped:", e)
    return idea


PROMO_SCHEMA = f"""Return JSON with keys:
- title: attention-grabbing, max 70 chars, in {LANGUAGE}, honest (no false promises)
- description: 2 short lines in {LANGUAGE} + a line with the call to action + a last line of 4-5 hashtags including #Shorts
- tags: list of 8 strings
- social_post: a ready-to-paste LinkedIn/X post in {LANGUAGE}, max 260 characters, with the call to action and 2-3 hashtags
- scenes: EXACTLY 5 scenes, each {{"text": ..., "keywords": [...]}}
   * text: ONE short spoken sentence (5-12 words) in {LANGUAGE}, plain text, no emojis
   * keywords: 3 ENGLISH stock-footage search terms (simple 1-2 word subjects people can SEE, never abstract words)"""


def make_promo_idea(history):
    prompt = f"""You write short vertical video advertisements (18-28 seconds when spoken) for a personal brand.
Brand name: {BRAND}
About the brand (the ONLY facts you may use): {ABOUT}
Call to action: {CTA or "Follow / subscribe"}
Language: {LANGUAGE}.
Angles already used (do NOT repeat): {history[-20:]}

Structure of the 5 scenes:
1 HOOK: a problem, question or curiosity gap the target viewer cares about (no greetings).
2-3 WHAT the brand offers, using only facts from the About text.
4 BENEFIT: what the viewer gets by following (no numbers or guarantees).
5 CTA: say the brand name and the call to action clearly.
Rules: never invent statistics, results, awards, clients, testimonials, prices or guarantees. No "best", "No.1", "guaranteed" claims.
Choose a different angle each time (problem-first, behind-the-scenes, myth-busting, value-first, question).
{PROMO_SCHEMA}"""
    idea = None
    for _ in range(3):
        try:
            cand = llm_json(prompt)
            if valid(cand) and len(cand["scenes"]) == 5 and cand.get("social_post"):
                idea = cand
                break
        except Exception as e:
            print("promo attempt failed:", e)
    if not idea:
        raise RuntimeError("Gemini/Groq ne sahi promo script nahi di")
    try:
        check = llm_json(f"""You are a strict ad compliance editor. Review this ad script JSON.
Remove or rewrite anything that is not supported by the About text: invented numbers, results, awards, clients,
testimonials, prices, guarantees, superlatives. Keep exactly 5 scenes, the same JSON schema and the language {LANGUAGE}.
Make sure scene 1 is a strong hook and scene 5 names the brand and the call to action.
About text: {ABOUT}
{PROMO_SCHEMA}

Script JSON:
{json.dumps(idea, ensure_ascii=False)}""")
        if valid(check) and len(check["scenes"]) == 5 and check.get("social_post"):
            idea = check
            print("Claims-check pass applied")
    except Exception as e:
        print("Claims-check pass skipped:", e)
    return idea


# ---------------------------------------------------------------- voice

async def _tts(texts):
    paths = []
    for i, t in enumerate(texts):
        p = W / f"scene{i}.mp3"
        for attempt in range(3):
            try:
                await edge_tts.Communicate(t, VOICE, rate=RATE).save(str(p))
                break
            except Exception as e:
                if attempt == 2:
                    raise
                print("tts retry:", e)
                await asyncio.sleep(3)
        paths.append(p)
    return paths


def make_voice(texts):
    """One voice file per scene -> exact scene durations. Returns (voice.wav, [durations])."""
    mp3s = asyncio.run(_tts(texts))
    durs, wavs = [], []
    for i, p in enumerate(mp3s):
        d = duration_of(p) + (0.75 if i == len(mp3s) - 1 else 0.22)
        w = W / f"scene{i}.wav"
        sh("ffmpeg", "-y", "-i", str(p), "-ar", "44100", "-ac", "1",
           "-af", "apad", "-t", f"{d:.3f}", str(w))
        durs.append(d)
        wavs.append(w)
    lst = W / "voice_list.txt"
    lst.write_text("".join(f"file '{w.name}'\n" for w in wavs))
    raw = W / "voice_raw.wav"
    sh("ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(raw))
    out = W / "voice_n.wav"
    sh("ffmpeg", "-y", "-i", str(raw), "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
       "-ar", "44100", "-ac", "1", str(out))
    return out, durs


# ---------------------------------------------------------------- footage

def search_pixabay(q):
    r = requests.get(
        "https://pixabay.com/api/videos/", timeout=60,
        params={"key": os.environ["PIXABAY_API_KEY"], "q": q[:95], "per_page": 12, "safesearch": "true"},
    )
    r.raise_for_status()
    out = []
    for h in r.json().get("hits", []):
        v = h.get("videos", {})
        pick = v.get("large") if (v.get("large", {}).get("url") and 0 < v["large"].get("size", 0) < 60e6) else None
        pick = pick or v.get("medium") or v.get("small")
        if not pick or not pick.get("url"):
            continue
        out.append({"id": f"pb{h['id']}", "url": pick["url"], "dur": h.get("duration", 0),
                    "portrait": pick.get("height", 0) > pick.get("width", 0)})
    return out


def search_pexels(q):
    r = requests.get(
        "https://api.pexels.com/videos/search", timeout=60,
        headers={"Authorization": os.environ["PEXELS_API_KEY"]},
        params={"query": q, "orientation": "portrait", "per_page": 10},
    )
    r.raise_for_status()
    out = []
    for v in r.json().get("videos", []):
        files = sorted(v.get("video_files", []), key=lambda f: abs((f.get("height") or 0) - 1920))
        if files:
            out.append({"id": f"px{v['id']}", "url": files[0]["link"], "dur": v.get("duration", 0), "portrait": True})
    return out


def search_clips(q):
    if os.environ.get("PEXELS_API_KEY"):
        try:
            res = search_pexels(q)
            if res:
                return res
        except Exception as e:
            print("pexels failed:", e)
    if os.environ.get("PIXABAY_API_KEY"):
        return search_pixabay(q)
    raise RuntimeError("PEXELS_API_KEY ya PIXABAY_API_KEY set karein")


def find_clip(keywords, seen, tag):
    for kw in keywords:
        try:
            cands = [c for c in search_clips(kw) if c["id"] not in seen and c["dur"] >= 2]
        except Exception as e:
            print(f"search '{kw}' failed: {e}")
            continue
        cands.sort(key=lambda c: not c["portrait"])  # keep relevance order, portrait first
        if not cands:
            continue
        c = random.choice(cands[:3])
        try:
            data = requests.get(c["url"], timeout=180).content
        except Exception as e:
            print("download failed:", e)
            continue
        p = W / f"clip_{tag}.mp4"
        p.write_bytes(data)
        seen.add(c["id"])
        print(f"scene {tag}: '{kw}' -> {c['id']}")
        return p
    return None


# ---------------------------------------------------------------- video

def render_scene(i, clip, dur):
    clip_dur = duration_of(clip)
    loop = clip_dur < dur + 0.3
    ss = 0 if loop else random.uniform(0, max(0, clip_dur - dur - 0.3))
    vf = (
        "scale=1166:2074:force_original_aspect_ratio=increase,"
        f"crop=1080:1920:x='(iw-1080)/2*(1+0.12*sin(t*0.35+{i}))':y='(ih-1920)/2',"
        "eq=contrast=1.06:saturation=1.12,fps=30,setsar=1,format=yuv420p"
    )
    out = W / f"seg{i}.mp4"
    cmd = ["ffmpeg", "-y"]
    if loop:
        cmd += ["-stream_loop", "-1"]
    cmd += ["-ss", f"{ss:.2f}", "-i", str(clip), "-t", f"{dur:.3f}", "-vf", vf, "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(out)]
    sh(*cmd)
    return out


PALETTES = [("0x0f2027", "0x2c5364"), ("0x1a1a2e", "0x0f3460"), ("0x2b1055", "0x7597de"), ("0x141e30", "0x243b55")]


def render_endcard(i, dur):
    c0, c1 = random.choice(PALETTES)
    out = W / f"seg{i}.mp4"
    sh("ffmpeg", "-y", "-f", "lavfi", "-i",
       f"gradients=s=1080x1920:d={dur:.3f}:r=30:c0={c0}:c1={c1}:speed=0.04",
       "-vf", "format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(out))
    return out


def ass_time(t):
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def build_ass(texts, durs, path, brand=None):
    """Big pop-in captions, 3 words at a time, timed by character count inside each scene."""
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font_name()},112,&H00FFFFFF,&H000000FF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,8,3,2,70,70,430,1
Style: Mark,{font_name()},54,&H00FFFFFF,&H000000FF,&H00000000,&H96000000,-1,0,0,0,100,100,2,0,1,3,1,8,60,60,110,1
Style: Brand,{font_name()},150,&H00FFFFFF,&H000000FF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,6,4,8,60,60,520,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines, t0 = [], 0.0
    for text, d in zip(texts, durs):
        words = re.sub(r"[{}\\]", "", text).split()
        chunks = [" ".join(words[k:k + 3]) for k in range(0, len(words), 3)] or [text]
        total = sum(len(c) for c in chunks) or 1
        speech = max(0.5, d - 0.25)
        t = t0
        for c in chunks:
            cd = speech * len(c) / total
            lines.append(
                f"Dialogue: 0,{ass_time(t)},{ass_time(t + cd)},Cap,,0,0,0,,"
                r"{\fscx82\fscy82\t(0,110,\fscx100\fscy100)}" + c
            )
            t += cd
        t0 += d
    if brand:
        brand = re.sub(r"[{}\\]", "", brand)
        end_start = sum(durs[:-1])
        lines.append(f"Dialogue: 1,{ass_time(0.3)},{ass_time(end_start)},Mark,,0,0,0,,{{\\fad(300,300)}}{brand}")
        lines.append(f"Dialogue: 1,{ass_time(end_start)},{ass_time(sum(durs))},Brand,,0,0,0,,{{\\fad(350,0)}}{brand}")
    pathlib.Path(path).write_text(head + "\n".join(lines) + "\n", encoding="utf-8")


def assemble(idea, out="video.mp4"):
    scenes = idea["scenes"]
    texts = [s["text"].strip() for s in scenes]
    voice, durs = make_voice(texts)
    total = sum(durs)

    seen, clips = set(), []
    last = len(scenes) - 1
    for i, s in enumerate(scenes):
        if PROMO and i == last:
            clips.append(None)  # brand end card, no footage
            continue
        kws = [k for k in s["keywords"] if isinstance(k, str)] + [kk for kk in idea.get("tags", [])[:2] if isinstance(kk, str)]
        clips.append(find_clip(kws + ["abstract background", "nature"], seen, i))
    got = [c for c in clips if c]
    if not got:
        raise RuntimeError("Koi footage nahi mili")
    segs = []
    for i, (c, d) in enumerate(zip(clips, durs)):
        if PROMO and i == last:
            segs.append(render_endcard(i, d))
        else:
            segs.append(render_scene(i, c or random.choice(got), d))

    lst = W / "list.txt"
    lst.write_text("".join(f"file '{s.name}'\n" for s in segs))
    sh("ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", "video_raw.mp4", cwd=W)

    vf = "null"
    if CAPTIONS:
        build_ass(texts, durs, W / "subs.ass", brand=BRAND if PROMO else None)
        vf = f"subtitles=subs.ass:fontsdir={FONTS_DIR}"

    outp = str(pathlib.Path(out).resolve())
    enc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", outp]
    if MUSIC:
        make_music(total + 1.0, W / "music.wav")
        fc = (f"[0:v]{vf}[vo];[1:a]asplit=2[v][vs];"
              f"[2:a]volume={MUSIC_VOLUME}[m0];"
              f"[m0][vs]sidechaincompress=threshold=0.04:ratio=6:attack=30:release=500[m];"
              f"[v][m]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]")
        sh("ffmpeg", "-y", "-i", "video_raw.mp4", "-i", "voice_n.wav", "-i", "music.wav",
           "-filter_complex", fc, "-map", "[vo]", "-map", "[a]", *enc, cwd=W)
    else:
        sh("ffmpeg", "-y", "-i", "video_raw.mp4", "-i", "voice_n.wav",
           "-filter_complex", f"[0:v]{vf}[vo]", "-map", "[vo]", "-map", "1:a", *enc, cwd=W)
    print(f"Video ready: {total:.1f}s, {len(scenes)} scenes")
    return out


# ---------------------------------------------------------------- upload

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
    out = pathlib.Path(OUT_DIR)
    out.mkdir(exist_ok=True)
    shutil.copy(path, out / "video.mp4")
    meta = {
        "id": datetime.datetime.utcnow().strftime("%Y%m%d-%H%M%S"),
        "title": idea["title"][:100],
        "description": idea["description"] + "\n\nStock footage: Pixabay/Pexels",
        "tags": idea["tags"],
    }
    if idea.get("social_post"):
        meta["social_post"] = idea["social_post"]
    (out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1))
    print("Saved for Apps Script:", meta["id"])


if __name__ == "__main__":
    if PROMO and not (BRAND and ABOUT):
        raise SystemExit("PROMO_BRAND aur PROMO_ABOUT variables set karein (repo Settings -> Variables)")
    history = load_history()
    idea = make_promo_idea(history) if PROMO else make_idea(history)
    print("Idea:", idea["title"])
    video = assemble(idea)
    if UPLOAD_MODE == "api":
        vid_id = upload(video, idea)
        print("Uploaded: https://youtube.com/watch?v=" + vid_id)
    else:
        publish_for_appscript(video, idea)
    history.append(idea["title"])
    HISTORY.write_text(json.dumps(history, ensure_ascii=False, indent=1))
