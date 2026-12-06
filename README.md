# Free daily YouTube Shorts agent

Roz khud: Gemini script likhta hai -> edge-tts awaaz -> Pexels free footage -> ffmpeg se video -> YouTube upload.
Sab kuch free hai (Gemini free API, edge-tts, Pexels, YouTube API, GitHub Actions).

## Aapko ye 5 kaam karne hain (sirf ek baar, ~15 minute)

### 1. Gemini API key
aistudio.google.com -> "Get API key" -> key copy karein. (Free tier)

### 2. Pexels API key
pexels.com/api -> free account -> key copy karein.

### 3. YouTube permission (sabse zaroori)
1. console.cloud.google.com -> naya project banayein.
2. "APIs & Services" -> Library -> "YouTube Data API v3" -> Enable.
3. OAuth consent screen -> External -> app ka naam kuch bhi -> "Test users" mein apna Gmail add karein.
4. Credentials -> Create credentials -> OAuth client ID -> Application type "Desktop app".
5. JSON download karke `client_secret.json` naam se isi folder mein rakhein.
6. Computer par: `pip install google-auth-oauthlib` phir `python get_refresh_token.py`.
   Browser mein login karke Allow karein. Terminal mein CLIENT_ID, CLIENT_SECRET, REFRESH_TOKEN print honge.
   (Agar computer nahi hai to Google Colab mein bhi chal sakta hai.)
7. OAuth consent screen ko "Publish app" kar dein, warna refresh token 7 din mein expire ho jata hai.

### 4. GitHub repo
1. github.com par naya **private** repo banayein.
2. Ye files upload karein: main.py, requirements.txt, get_refresh_token.py, README.md.
3. `daily.yml` ko `.github/workflows/daily.yml` path par rakhein (Add file -> Create new file -> naam mein `.github/workflows/daily.yml` likhein).
4. Settings -> Secrets and variables -> Actions:
   - Secrets: GEMINI_API_KEY, PEXELS_API_KEY, YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN
   - Variables (optional): CHANNEL_NICHE, LANGUAGE (Urdu/Hindi/English), VOICE, PRIVACY

### 5. Test
Actions tab -> daily-video -> Run workflow. Video ban kar upload ho jayegi. Uske baad har roz 10 AM (PKT) par khud chalegi.

## Dhyan dein
- Naye Google project ke upload YouTube private lock kar sakta hai jab tak audit na ho. Pehle PRIVACY=private rakhein, video dekhein, phir manually public karein ya audit request karein.
- Awaaz ke liye VOICE: Urdu `ur-PK-AsadNeural` / `ur-PK-UzmaNeural`, Hindi `hi-IN-MadhurNeural`, English `en-US-GuyNeural`.
- GitHub Actions free private repo par 2000 minute/mahina deta hai; ye job ~3-5 minute leti hai.
