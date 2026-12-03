# Creator Studio — स्थापना और पहली बार सेटअप

यह नया नियंत्रण केंद्र केवल इस Private Repository पर काम करता है। पुराने Repositories, उनके Secrets, queues और schedules अपने-आप इसमें स्थानांतरित नहीं होते।

## 1. Dashboard अपने Windows कंप्यूटर पर खोलें

1. GitHub पर इस Private Repository को खोलें।
2. Code → Download ZIP चुनें और ZIP को अपने कंप्यूटर पर Extract करें।
3. Python 3 उपलब्ध होना चाहिए।
4. Extract किए गए folder में `Open-Creator-Studio.bat` पर double-click करें।
5. Browser में local address खुलेगा: `http://127.0.0.1:8765/studio/dashboard.html`.
6. Command window खुली रहने दें। Dashboard का काम पूरा होने पर Ctrl+C दबाकर local server रोक सकते हैं।

Server केवल `127.0.0.1` पर bind होता है; यह LAN पर दूसरे computers के लिए खुला नहीं है।

## 2. Dashboard का GitHub token बनाएं

GitHub → Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token.

- Resource owner: `lettermanagementorthosgpgi-coder`
- Repository access: Only select repositories
- केवल `jyotirling-creator-studio) चुनें
- Repository permissions:
  - Contents: Read and write
  - Actions: Read and write
  - Metadata: Read-only

Token को dashboard के GitHub connection box में भरकर Connect करें। इसे ChatGPT, email, screenshot, या code file में साझा न करें। Dashboard token को localStorage/cookies में save नहीं करता।

## 3. New Repository में Actions Secrets जोड़ें

Repository → Settings → Secrets and variables → Actions → New repository secret.

### YouTube Live / SEO
- `YOUTUBE_TOKEN_JSON` — YouTube Live Scheduler का authorized-user OAuth JSON.
- `GEMINI_API_KEY` — मौजूदा SEO generator के लिए, जब Gemini इस्तेमाल हो.
- `OPENAI_API_KEY` — configured AI fallback / SBV research के लिए.

### YouTube Shorts publishing
- `YOUTUBE_CLIENT_ID`
- `YOUTUBE_CLIENT_SECRET`
- `YOUTUBE_REFRESH_TOKEN` — YouTube upload permission वाला refresh token.

### Facebook Reels और Pages
- `FACEBOOK_PAGE_ACCESS_TOKEN`
- `FACEBOOK_PAGE_ID`

GitHub पुराने repository Secrets की वास्तविक values पढ़ने या उन्हें स्वतः copy करने नहीं देता। उन्हें नए repository में अलग से configure करना होगा। कोई भी secret ChatGPT को न भेजें।

Optional Repository Variables:
- `OPENAI_MODEL`
- `SITE_BASE_URL`

## 4. पूरा पाठ paste करके SEO बनाना

- Dashboard के बड़े बॉक्स में आज का पूरा पाठ/lesson Copy-Paste करें (अधिकतम 20,000 अक्षर)।
- Thumbnail Tiny Title / Hook में अपना Hook दें। Subject में thumbnail पर दिखने वाला अध्याय/lesson नाम लिखें।
- AI केवल आपके paste किए हुए पाठ और दिए गए Hook से SEO Title, Description, Hashtags और Tags बनाएगा।
- भगवद्गीता या शिव पुराण की PDF download/sync, अध्याय की online scripture lookup या अलग source token की जरूरत नहीं है।

## 5. पहला Thumbnail / Live test

1. Dashboard में Programme चुनें।
2. पूरे पाठ को Copy-Paste करें (अधिकतम 20,000 अक्षर)। अपना Hook और thumbnail पर दिखने वाला lesson नाम लिखें।
3. तारीख और समय भारत के समय (Asia/Kolkata) में भरें।
4. Generate Thumbnail Preview दबाएँ और पूरा चित्र जाँचें।
5. Preview सही होने पर approval checkbox चुनें।
6. Approve and Schedule YouTube Live दबाएँ।

Live workflow sequential config.json से अगला पाठ नहीं उठाता। यह वही custom topic और schedule इस्तेमाल करता है जो dashboard में दर्ज किए गए हैं। YouTube पर Broadcast schedule होगा; stream source से actual Live शुरू करना अलग streaming step है।

## 6. Shorts workflow

1. Dashboard के Release Tag के लिए GitHub Releases में नया Creator Studio Release बनाएं।
2. उसमें एक SBV file upload करें।
3. Dashboard में Research SBV and Create Manifest चलाएँ।
4. उसी Release में source.mp4 upload करें।
5. Render Shorts from Manifest चलाएँ।
6. Load Release Shorts दबाएँ।
7. प्रत्येक Short का actual MP4 preview चलाकर देखें; उसके बाद ही अलग-अलग YouTube या Facebook approval दें।
8. हर Short के लिए schedule date/time भी चुनें।

SBV research में OpenAI API use होता है; उसके usage की billing OpenAI API account की होगी। यह ChatGPT subscription से अलग है।

## 7. सुरक्षा सीमाएँ

- कोई Live Broadcast / Short / Reel इस setup प्रक्रिया में publish नहीं किया गया है।
- YouTube और Facebook queues नई तथा खाली हैं।
- हर Live के लिए thumbnail approval जरूरी है।
- हर Short को actual video preview और अलग approval के बाद ही queue में डाला जाता है।
- SBV workflow केवल manifest asset को add/replace करता है; source.mp4 और दूसरे Release assets को delete नहीं करता।
- Existing repositories तब तक वैसे ही चलती रहेंगी जब तक आप अलग से नए system को production में अपनाने की अनुमति न दें।
