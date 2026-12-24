import json
from abc import ABC, abstractmethod

class ContentProvider(ABC):
    @abstractmethod
    def generate(self, profile, genre=None, user_prompt=None): ...
    def suggest(self, genre=None, profile=None): return None
    def improve_prompt(self, user_prompt, genre=None, profile=None): return None

CAN_DO = ("AI-generated cinematic background images, slow zoom (Ken Burns) motion on every scene, "
          "big UPPERCASE movie-style title text with bold cinematic fonts, voiceover narration reading "
          "the script, background music, up to 7 scenes totalling under a minute")
CANNOT_DO = ("letter-by-letter or word-by-word text animation, explosions/fire/spark effects, animated "
             "graphics or motion graphics, 3D animation, fancy transitions, real video footage, faces, "
             "or any moving on-screen elements — every scene is a cinematic still image with text")

def improve_query(user_prompt, genre=None, profile=None):
    return (
        f"A user typed this brief for an Instagram reel made by an automated video generator: \"{user_prompt}\"\n\n"
        f"The generator CAN do: {CAN_DO}.\n"
        f"The generator CANNOT do: {CANNOT_DO}.\n\n"
        "Rewrite the brief so it keeps the user's core goal, subject and mood, but asks only for achievable "
        "things — translate the effects they wanted (e.g. 'letter by letter like a movie title') into achievable "
        "cinematic language (e.g. 'a dramatic movie-style title reveal of the name in big bold letters on an "
        "epic cinematic background'). Keep it under 40 words. Return ONLY the rewritten brief text — no quotes, "
        "no explanation, no preamble."
    )

def fallback_improved_prompt(prompt):
    """Rule-based rewrite when the AI can't be reached."""
    import re
    t = prompt
    for pat, rep in [
        (r"letter[- ]by[- ]letter\S*", "a bold movie-style title reveal"),
        (r"\b(explod\w*|blast\w*|fire\s*effect\w*|explosion\w*)\b", "dramatic cinematic lighting"),
        (r"\b(animat\w*|3d|vfx|special effect\w*|motion graphic\w*|transition\w*)\b", "cinematic zoom"),
        (r"\bneon\s*effect\w*\b", "glowing neon-style colours"),
    ]:
        t = re.sub(pat, rep, t, flags=re.I)
    t = re.sub(r"\s{2,}", " ", t).strip(" ,.")
    if t.lower() == prompt.lower().strip(" ,."):
        t = f"{prompt} — as a dramatic cinematic reel with big movie-style text on epic AI-generated backgrounds"
    return t

TEXT_FIELDS = ["topic", "hook", "title", "script", "caption", "hashtags", "cover_text", "cta"]

import re
_ECHO_RE = re.compile(r"\b(create|make|design)\b[^,.]{0,30}\b(video|title|reel|intro)\b|\bthe video (should|will|must)\b|\bthe prompt\b|\blike a movie\b", re.I)

def scrub_echo(headline, topic):
    """Safety net: if the AI echoed the user's instructions into a headline, replace it
    with a short title built from the video's actual subject."""
    h = str(headline).strip()
    if not _ECHO_RE.search(h):
        return h
    words = [w for w in re.findall(r"[A-Za-z\u0080-\uFFFF]+", str(topic or ""))
             if len(w) > 2 and w.lower() not in {"create", "make", "video", "title", "using", "the", "like", "with", "name"}]
    if words:
        return " ".join(w.upper() for w in words[:4])
    return "THIS IS THE STORY"

def normalize_plan(data, target_duration):
    if not isinstance(data, dict):
        raise ValueError("AI response must be a JSON object")
    plan = {k: str(data.get(k) or "") for k in TEXT_FIELDS}
    try:
        plan["quality_score"] = max(0.0, min(100.0, float(data.get("quality_score") or 0)))
    except (TypeError, ValueError):
        raise ValueError("AI response has invalid quality_score")
    scenes = data.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise ValueError("AI response must contain a non-empty scenes list")
    parsed = []
    for s in scenes:
        if isinstance(s, dict):
            headline, voiceover = s.get("headline"), s.get("voiceover_text", "")
        elif isinstance(s, (list, tuple)) and len(s) == 3:
            headline, voiceover = s[0], s[1]
        else:
            raise ValueError("AI response scenes must be [headline, voiceover, duration]")
        if not headline or not str(headline).strip():
            raise ValueError("AI response scene is missing a headline")
        parsed.append((scrub_echo(headline, data.get("topic")), str(voiceover), 1))
    total_target = max(7, int(target_duration))
    weights = []
    for s in scenes:
        try:
            weights.append(max(1, int(float(s[2] if isinstance(s, (list, tuple)) else s.get("duration", 1)))))
        except (TypeError, ValueError, IndexError, KeyError):
            weights.append(1)
    total = sum(weights)
    scaled = [max(1, int(round(w * total_target / total))) for w in weights]
    drift = total_target - sum(scaled)
    scaled[scaled.index(max(scaled))] += drift if scaled[scaled.index(max(scaled))] + drift >= 1 else 0
    plan["scenes"] = [(h, v, d) for (h, v, _), d in zip(parsed, scaled)]
    plan["script"] = plan["script"] or " ".join(v for _, v, _ in plan["scenes"])
    return plan

class MockContentProvider(ContentProvider):
    def generate(self, p, genre=None, user_prompt=None):
        import hashlib
        brief = (user_prompt or "").strip()
        topic = brief or f"5 practical AI skills for {p.target_audience}"
        seed = int(hashlib.md5(f"{topic}|{genre}".encode()).hexdigest(), 16)
        short = topic if len(topic) <= 60 else topic[:57] + "..."
        hooks = [
            f"Stop scrolling — {short.lower()} is simpler than you think.",
            f"Nobody explains {short.lower()} like this.",
            f"You're 30 seconds away from understanding {short.lower()}.",
            f"The honest truth about {short.lower()} in 30 seconds.",
        ]
        hook = hooks[seed % len(hooks)]
        scene_sets = [
          [
            ("The idea", f"Let's break down '{short}' into one simple step you can do today.", 4),
            ("Why it matters", f"Most {p.target_audience} skip this — and it costs them time.", 4),
            ("Step 1: Start small", f"Pick the easiest part of '{short[:40]}' and do it once.", 4),
            ("Step 2: Repeat it", f"Make it a tiny daily habit. Consistency beats intensity every time.", 5),
            ("Step 3: Measure", f"Track one number for a week and watch what changes.", 5),
            ("Avoid this", f"Don't overcomplicate '{short[:30]}'. One step at a time wins.", 4),
            ("Save this", f"Save this Reel and try step 1 today.", 4),
          ],
          [
            ("Quick start", f"Everything you need to know about '{short[:40]}' in 30 seconds.", 4),
            ("The problem", f"Most guides on this are too long. Here's the short version.", 4),
            ("Key insight", f"'{short[:40]}' works best when you focus on one audience: {p.target_audience}.", 4),
            ("Do this now", f"Write down one action you'll take from '{short[:30]}' today.", 5),
            ("Pro tip", f"Batch it: do it once a week, not every day. Same result, less effort.", 5),
            ("Common mistake", f"Trying to perfect it before starting. Ship it, then improve.", 4),
            ("Your turn", f"Comment your biggest takeaway and save this for later.", 4),
          ],
          [
            ("Quick story", f"A {p.target_audience} asked me about '{short[:40]}'. Here's what I told them.", 4),
            ("Truth 1", f"You don't need expensive tools to start with '{short[:30]}'.", 4),
            ("Truth 2", f"You need a clear plan and 15 minutes a day. That's it.", 4),
            ("The playbook", f"Learn one thing, apply it the same day, note the result.", 5),
            ("The payoff", f"In 30 days, '{short[:30]}' stops feeling hard and starts feeling normal.", 5),
            ("Watch out", f"Skipping the 'apply same day' part is why most people stall.", 4),
            ("Takeaway", f"Follow for more on '{short[:30]}' and save this Reel.", 4),
          ],
        ]
        scenes = scene_sets[seed % len(scene_sets)]
        titles = [
          short,
          f"How to: {short}",
          f"{short} (in 30 seconds)",
          f"The simple guide to {short}",
        ]
        captions = [
          f"Everything about '{short[:50]}' — broken into one small step at a time. Which step are you starting with? ⬇️",
          f"No fluff, just the fastest path through '{short[:50]}'. Save this and try step 1 today. 💾",
          f"If you're a {p.target_audience}, this 30-second breakdown of '{short[:40]}' is for you. Share it with someone who needs it. 🚀",
        ]
        ctas = [
          "Save this and do step 1 today.",
          "Comment your takeaway below.",
          "Follow for more like this.",
        ]
        genre_tags = {
          "Education": "#Learning #StudyTips #Education #StudentLife",
          "Business": "#SmallBusiness #Entrepreneur #BusinessTips #Startup",
          "Comedy": "#Comedy #Funny #Relatable #Meme",
          "Fitness": "#Fitness #Workout #HealthTips #GymLife",
          "Food": "#Food #Recipe #Foodie #Cooking",
          "Lifestyle": "#Lifestyle #DailyRoutine #SelfImprovement #Inspiration",
        }
        base_tags = genre_tags.get(genre or "", "#HowTo #Tips #Growth")
        script = " ".join(x[1] for x in scenes)
        return {
          "topic": topic, "hook": hook, "title": titles[seed % len(titles)],
          "script": script,
          "caption": captions[seed % len(captions)],
          "hashtags": f"{base_tags} #Reels #Viral",
          "cover_text": short[:60], "cta": ctas[(seed // 2) % len(ctas)],
          "quality_score": 80 + (seed % 15), "scenes": scenes
        }


def build_prompt(p, genre=None, user_prompt=None):
    parts = [
        f"Create a {p.preferred_duration}-second Instagram Reel plan for the brand "
        f"'{p.brand_name}'. Target audience: {p.target_audience}. "
        f"Country: {p.country}. Language: {p.language}. Tone: {p.tone}. "
        f"Objective: {p.objective}."
    ]
    if genre: parts.append(f"Content genre/category: {genre}.")
    if user_prompt and user_prompt.strip():
        parts.append(
            f"The user's brief for this video: \"{user_prompt.strip()}\"\n"
            "RULES: This brief is the entire subject of the video. Every scene must directly and "
            "specifically teach, show, or say something concrete about THIS brief — not about the topic "
            "in general. Use the exact subject, names, numbers, and details from the brief wherever they "
            "appear. Do NOT produce a generic '5 tips' video that could apply to anything. If the brief "
            "asks for specific tips/steps/dishes/tools, give exactly those, expanded with specifics.\n"
            "CRITICAL: The brief may be phrased as an instruction (e.g. 'Create a title using the name "
            "Phani Kumar'). NEVER put the instruction itself in the video. Execute it instead: the video "
            "must show the RESULT (e.g. scenes presenting 'PHANI KUMAR' as a title with content about "
            "him), not sentences about creating titles. The words 'create', 'make a video', 'the video "
            "should' must never appear in any scene."
        )
    else:
        parts.append(f"Topics to include: {p.topics_include or 'none'}. Topics to avoid: {p.topics_exclude or 'none'}.")
    header = " \n".join(parts) + "\n\n"
    return header + (
        "Return ONLY a JSON object with exactly these keys:\n"
        "- topic (string, <=200 chars, taken from the user's brief)\n"
        "- hook (string, one punchy first line that names the brief's subject)\n"
        "- title (string)\n- script (string, all voiceover text joined)\n"
        "- caption (string, Instagram caption)\n- hashtags (string, space-separated #tags)\n"
        "- cover_text (string, <=60 chars)\n- cta (string, call to action)\n"
        f"- quality_score (number 0-100)\n"
        f"- scenes: a list of exactly 7 items, each a [headline, voiceover_text, duration] "
        f"array where durations are integers and all 7 durations sum to {p.preferred_duration}.\n"
        "Scene structure: hook -> context -> 3-4 concrete, specific points about the brief -> payoff -> CTA. "
        "Headlines are big on-screen text: max 5 words, UPPERCASE-friendly, each mentioning a specific point "
        "from the brief (never generic like 'THE IDEA' or 'STEP 1'). Voiceover text: 1-2 sentences each, "
        "specific to the brief, no filler.\n\n"
        "EXAMPLE of executing an instruction-style brief correctly. Brief: \"Create a title using the name "
        "Phani Kumar, like a movie title\" — CORRECT first scene: [\"PHANI KUMAR\", \"Introducing Phani "
        "Kumar — this is his story.\", 4]. WRONG first scene: [\"Create a title\", \"Let's create a title "
        "for Phani Kumar.\", 4]. The video shows the RESULT, never mentions making videos.\n\n"
        "FINAL CHECK before answering: if any scene text contains 'create', 'make a video', 'the video "
        "should', 'the prompt', or 'title like a movie', you have failed — rewrite that scene to show the "
        "outcome instead.\n\n"
        "Respond with JSON only, no markdown fences, no commentary."
    )

class GeminiContentProvider(ContentProvider):
    def __init__(self, api_key, model, base_url="https://generativelanguage.googleapis.com/v1beta"):
        import httpx
        self.api_key, self.model, self.base_url = api_key, model, base_url
        self.httpx = httpx

    def _post(self, payload):
        """POST to Gemini with automatic retries on transient server errors (429/5xx)."""
        import time
        last = None
        for attempt in range(4):
            with self.httpx.Client(timeout=90) as c:
                r = c.post(
                    f"{self.base_url}/models/{self.model}:generateContent",
                    params={"key": self.api_key}, json=payload,
                )
            if r.status_code in (429, 500, 502, 503, 504):
                last = r
                time.sleep(3 * (attempt + 1))   # 3s, 6s, 9s, 12s backoff
                continue
            return r
        return last

    def generate(self, p, genre=None, user_prompt=None):
        r = self._post({
                    "contents": [{"parts": [{"text": build_prompt(p, genre=genre, user_prompt=user_prompt)}]}],
                    "systemInstruction": {"parts": [{"text": "You are an expert short-form video scriptwriter. Follow the user's brief precisely and specifically. Output only valid JSON."}]},
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.8},
                })
        if r.status_code == 401 or r.status_code == 403:
            raise ValueError("Gemini rejected the API key (check GEMINI_API_KEY)")
        if r.status_code == 429:
            raise ValueError("Gemini rate limit reached; retry shortly")
        if r.status_code in (500, 502, 503, 504):
            raise ValueError("Gemini is temporarily overloaded (server error) — please click 🔁 to retry in a minute")
        if r.status_code >= 400:
            raise ValueError(f"Gemini API error {r.status_code}")
        try:
            text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError):
            raise ValueError("Gemini returned an unexpected response shape")
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            raise ValueError("Gemini returned non-JSON content")
        return normalize_plan(data, p.preferred_duration)

    def suggest(self, genre=None, profile=None):
        q = (f"List exactly 4 short, catchy Instagram Reel topic ideas for the genre '{genre or 'general'}'"
             + (f" for the brand '{profile.brand_name}' targeting {profile.target_audience}." if profile else ".")
             + " One idea per line, no numbering, no quotes, no extra text.")
        with self.httpx.Client(timeout=60) as c:
            r = c.post(
                f"{self.base_url}/models/{self.model}:generateContent",
                params={"key": self.api_key},
                json={"contents": [{"parts": [{"text": q}]}],
                      "generationConfig": {"temperature": 1.0}},
            )
        if r.status_code >= 400: return None
        try: text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError): return None
        lines = [l.strip(" -\"'") for l in text.splitlines() if l.strip()]
        return [l for l in lines if 3 < len(l) < 120][:4] or None

    def improve_prompt(self, user_prompt, genre=None, profile=None):
        with self.httpx.Client(timeout=60) as c:
            r = c.post(
                f"{self.base_url}/models/{self.model}:generateContent",
                params={"key": self.api_key},
                json={"contents": [{"parts": [{"text": improve_query(user_prompt, genre, profile)}]}],
                      "generationConfig": {"temperature": 0.6}},
            )
        if r.status_code >= 400: return None
        try: text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError, TypeError): return None
        text = text.strip().strip('"')
        return text if 0 < len(text) <= 400 else None

class OpenAICompatibleContentProvider(ContentProvider):
    def __init__(self, base_url, model, api_key="", json_mode=True):
        import httpx
        self.base_url, self.model = base_url.rstrip("/"), model
        self.api_key, self.json_mode = api_key, json_mode
        self.httpx = httpx

    def generate(self, p, genre=None, user_prompt=None):
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": "You are an assistant that outputs only valid JSON."},
                {"role": "user", "content": build_prompt(p, genre=genre, user_prompt=user_prompt)},
            ],
            "temperature": 0.8,
        }
        if self.json_mode:
            payload["response_format"] = {"type": "json_object"}
        with self.httpx.Client(timeout=180) as c:
            r = c.post(f"{self.base_url}/chat/completions", headers=headers, json=payload)
        if r.status_code in (401, 403):
            raise ValueError("Your AI rejected the credentials (check CUSTOM_AI_API_KEY)")
        if r.status_code == 429:
            raise ValueError("Your AI is rate limited; retry shortly")
        if r.status_code >= 400:
            raise ValueError(f"AI endpoint error {r.status_code} (check CUSTOM_AI_BASE_URL and CUSTOM_AI_MODEL)")
        try:
            text = r.json()["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise ValueError("AI endpoint returned an unexpected response shape")
        try:
            data = json.loads(text)
        except (json.JSONDecodeError, TypeError):
            raise ValueError("AI returned non-JSON content (try CUSTOM_AI_JSON_MODE=false if your server handles JSON prompting only)")
        return normalize_plan(data, p.preferred_duration)

    def suggest(self, genre=None, profile=None):
        headers = {"Content-Type": "application/json"}
        if self.api_key: headers["Authorization"] = f"Bearer {self.api_key}"
        q = (f"List exactly 4 short, catchy Instagram Reel topic ideas for the genre '{genre or 'general'}'"
             + (f" for the brand '{profile.brand_name}' targeting {profile.target_audience}." if profile else ".")
             + " One idea per line, no numbering, no quotes, no extra text.")
        payload = {"model": self.model, "messages": [{"role": "user", "content": q}], "temperature": 1.0}
        with self.httpx.Client(timeout=60) as c:
            r = c.post(f"{self.base_url}/chat/completions", headers=headers, json=payload)
        if r.status_code >= 400: return None
        try: text = r.json()["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError): return None
        lines = [l.strip(" -\"'") for l in text.splitlines() if l.strip()]
        return [l for l in lines if 3 < len(l) < 120][:4] or None

    def improve_prompt(self, user_prompt, genre=None, profile=None):
        headers = {"Content-Type": "application/json"}
        if self.api_key: headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {"model": self.model, "messages": [{"role": "user", "content": improve_query(user_prompt, genre, profile)}], "temperature": 0.6}
        with self.httpx.Client(timeout=60) as c:
            r = c.post(f"{self.base_url}/chat/completions", headers=headers, json=payload)
        if r.status_code >= 400: return None
        try: text = r.json()["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError): return None
        text = text.strip().strip('"')
        return text if 0 < len(text) <= 400 else None
