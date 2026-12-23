import json
from abc import ABC, abstractmethod

class ContentProvider(ABC):
    @abstractmethod
    def generate(self, profile, genre=None, user_prompt=None): ...
    def suggest(self, genre=None, profile=None): return None

TEXT_FIELDS = ["topic", "hook", "title", "script", "caption", "hashtags", "cover_text", "cta"]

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
        parsed.append((str(headline), str(voiceover), 1))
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
        brief = (user_prompt or "").strip()
        topic = brief or f"5 practical AI skills for {p.target_audience}"
        hook = "Your next career advantage may not be another certificate."
        scenes = [
          ("Here's the idea", f"{topic[:120]} — let's break it down fast.", 4),
          ("Why it matters", f"Most people in {p.target_audience} overlook this completely.", 4),
          ("Start simple", f"Begin with the basics of {topic[:80]}. Keep it repeatable.", 4),
          ("Make it a habit", f"Turn it into a small daily action. Consistency beats intensity.", 5),
          ("Measure the result", f"Track one number for a week and see what improves.", 5),
          ("Avoid this mistake", f"Don't overcomplicate it. One step at a time wins.", 4),
          ("Save this", f"Save this Reel and try one tip today.", 4),
        ]
        script = " ".join(x[1] for x in scenes)
        return {
          "topic": topic, "hook": hook, "title": "5 AI Skills That Matter at Work",
          "script": script,
          "caption": "AI fluency is becoming a practical workplace skill. Start with one capability, use it responsibly, and measure the outcome.",
          "hashtags": "#AISkills #CareerGrowth #TechCareers #FutureOfWork #IndiaTech",
          "cover_text": "5 AI Skills You Need", "cta": "Save this and practise one skill this week.",
          "quality_score": 88, "scenes": scenes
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
        parts.append(f"The user's brief for this video (build the whole script around it): \"{user_prompt.strip()}\"")
    else:
        parts.append(f"Topics to include: {p.topics_include or 'none'}. Topics to avoid: {p.topics_exclude or 'none'}.")
    header = " ".join(parts) + "\n\n"
    return header + (
        "Return ONLY a JSON object with exactly these keys:\n"
        "- topic (string, <=200 chars)\n- hook (string, one punchy first line)\n"
        "- title (string)\n- script (string, all voiceover text joined)\n"
        "- caption (string, Instagram caption)\n- hashtags (string, space-separated #tags)\n"
        "- cover_text (string, <=60 chars)\n- cta (string, call to action)\n"
        f"- quality_score (number 0-100)\n"
        f"- scenes: a list of exactly 7 items, each a [headline, voiceover_text, duration] "
        f"array where durations are integers and all 7 durations sum to {p.preferred_duration}.\n\n"
        "Respond with JSON only, no markdown fences, no commentary."
    )

class GeminiContentProvider(ContentProvider):
    def __init__(self, api_key, model, base_url="https://generativelanguage.googleapis.com/v1beta"):
        import httpx
        self.api_key, self.model, self.base_url = api_key, model, base_url
        self.httpx = httpx

    def generate(self, p, genre=None, user_prompt=None):
        with self.httpx.Client(timeout=90) as c:
            r = c.post(
                f"{self.base_url}/models/{self.model}:generateContent",
                params={"key": self.api_key},
                json={
                    "contents": [{"parts": [{"text": build_prompt(p, genre=genre, user_prompt=user_prompt)}]}],
                    "generationConfig": {"responseMimeType": "application/json", "temperature": 0.8},
                },
            )
        if r.status_code == 401 or r.status_code == 403:
            raise ValueError("Gemini rejected the API key (check GEMINI_API_KEY)")
        if r.status_code == 429:
            raise ValueError("Gemini rate limit reached; retry shortly")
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
