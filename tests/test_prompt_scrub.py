from app.providers import normalize_plan, scrub_echo

PLAN = {"topic": "Create a title using the name Phani Kumar like a movie",
        "hook": "h", "title": "t", "script": "s", "caption": "c",
        "hashtags": "#a", "cover_text": "cv", "cta": "cta", "quality_score": 85}

def test_echo_headline_is_scrubbed_to_subject():
    PLAN["scenes"] = [["Create a title for Phani Kumar", "v", 4], ["MEET PHANI", "v", 4]]
    scenes = normalize_plan(PLAN, 8)["scenes"]
    assert "PHANI" in scenes[0][0]
    assert "create" not in scenes[0][0].lower()

def test_instruction_phrases_are_scrubbed():
    PLAN["scenes"] = [["The video should feel cinematic", "v", 4]]
    scenes = normalize_plan(PLAN, 4)["scenes"]
    assert "video should" not in scenes[0][0].lower()

def test_clean_headlines_pass_through():
    assert scrub_echo("MEET PHANI", "Phani Kumar story") == "MEET PHANI"
    assert scrub_echo("5 AI TOOLS", "AI tools") == "5 AI TOOLS"
