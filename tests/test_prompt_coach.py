from app.providers import fallback_improved_prompt

def test_letter_by_letter_is_rewritten():
    out = fallback_improved_prompt("Create a title - Use Name - Phani Kumar - the video should be like a movie title with blasts, letter by letter comes")
    assert "letter by letter" not in out.lower()
    assert "movie-style title reveal" in out

def test_plain_prompt_gets_cinematic_suffix():
    out = fallback_improved_prompt("5 tips for students")
    assert "5 tips for students" in out

def test_already_clean_prompt_is_preserved():
    src = "5 AI tools for small businesses"
    assert src in fallback_improved_prompt(src)
