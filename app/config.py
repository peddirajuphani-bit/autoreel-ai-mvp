from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "AutoReel AI"
    secret_key: str = "change-me"
    database_url: str = "sqlite:///./data/autoreel.db"
    cookie_secure: bool = False
    public_base_url: str = "http://localhost:8000"
    storage_dir: str = "./storage"
    instagram_publish_enabled: bool = False
    meta_api_version: str = "v24.0"
    meta_app_id: str = ""
    meta_app_secret: str = ""
    meta_redirect_uri: str = "http://localhost:8000/api/instagram/callback"
    ai_provider: str = "mock"
    custom_ai_base_url: str = "http://localhost:11434/v1"
    custom_ai_model: str = "llama3.1"
    custom_ai_api_key: str = ""
    custom_ai_json_mode: bool = True
    ollama_base_url: str = "http://localhost:11434/v1"
    ollama_model: str = "llama3.2"
    voiceover_enabled: bool = True
    music_enabled: bool = True
    tts_voice: str = "en-IN-NeerjaNeural"
    music_dir: str = "./music"
    music_volume: float = 0.12
    video_font: str = ""
    movie_style: bool = True
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"
    ai_backgrounds: bool = True
    uploads_dir: str = "./uploads"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
settings = Settings()

