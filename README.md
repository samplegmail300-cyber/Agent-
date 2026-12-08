# AI Shorts Agent

An autonomous pipeline that writes, produces and publishes YouTube Shorts every day. It runs entirely in the cloud on free tiers, needs no machine of mine to be switched on, and emails me when something goes wrong.

## What it does

Every day the agent:

1. Writes a short script split into scenes (hook first, comment-bait last) with Gemini.
2. Runs a second **fact-check pass** that removes doubtful or exaggerated claims.
3. Records a voice-over **per scene**, so every sentence has exact timing.
4. Finds stock footage **for each sentence** instead of one random clip for the whole video.
5. Renders animated captions, synthesized background music and voice ducking with ffmpeg.
6. Publishes the video to YouTube and sends me an email with the link.

A second **promo mode** produces short brand advertisements (hook, offer, benefit, call to action, brand end card) and writes a ready-to-paste LinkedIn / X post for each one.

## Architecture

```mermaid
flowchart LR
    A[GitHub Actions<br/>daily cron] --> B[Gemini<br/>script + fact-check]
    B --> C[edge-tts<br/>voice per scene]
    B --> D[Pixabay / Pexels<br/>footage per scene]
    C --> E[ffmpeg<br/>captions, music, ducking]
    D --> E
    E --> F[GitHub Release]
    F --> G[Google Apps Script<br/>runs in my Google account]
    G --> H[YouTube upload]
    G --> I[Email notification]
```

Uploading from Google Apps Script instead of a stored OAuth refresh token means there is no token that expires and has to be renewed by hand.

## Features

- **Scene-based scripts** with rotating formats (myth vs fact, one surprising number, mini story, and more).
- **Captions** in Urdu, Arabic, Hindi or English, rendered right-to-left correctly through libass.
- **Original music**: a small generative synthesizer, so there are no copyright claims and nothing to download.
- **Reliability**: retries on API failures, automatic fallback from Gemini to Groq, an atomic release update, and email alerts for failed uploads or a missing daily video.
- **Promo mode** that only uses facts I provide about my brand, and never invents statistics, clients or testimonials.

## Tech stack

Python, Google Gemini, Groq (fallback), edge-tts, ffmpeg and libass, NumPy, GitHub Actions, Google Apps Script, YouTube Data API.

## Project structure

```
main.py                    pipeline: script, voice, footage, render, publish
music.py                   generative background music
get_refresh_token.py       optional: direct API upload mode
apps-script/Code.gs        uploader and notifications (runs in Google Apps Script)
.github/workflows/
    daily.yml              daily facts video
    promo.yml              brand advertisement (Mon / Wed / Fri)
```

## Configuration

Secrets (repository settings): `GEMINI_API_KEY`, `PIXABAY_API_KEY` or `PEXELS_API_KEY`, optional `GROQ_API_KEY`.

Variables (all optional):

| Variable | Purpose |
|---|---|
| `CHANNEL_NICHE` | Topic of the daily channel |
| `LANGUAGE`, `VOICE`, `VOICE_RATE` | Narration language, voice and speed |
| `MUSIC`, `MUSIC_VOLUME` | `off` disables music, volume defaults to `0.17` |
| `CAPTIONS` | `off` disables captions |
| `PROMO_BRAND`, `PROMO_ABOUT`, `PROMO_CTA` | Brand, facts about it and call to action for promo videos |
| `PROMO_LANGUAGE`, `PROMO_VOICE` | Override language and voice for promo videos |

## Setup in short

1. Add the secrets and variables above.
2. Create a Google Apps Script project, paste `apps-script/Code.gs`, enable the YouTube advanced service, and run `setup` once.
3. Run the **daily-video** workflow manually to test. It then runs on its own schedule.

## Responsible use

Videos are made with AI and should be marked as altered or synthetic content in YouTube Studio. Stock footage comes from Pixabay and Pexels under their licenses. Scripts go through an automatic fact-check, but a human should still review the output regularly.
