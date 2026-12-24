from datetime import datetime
from pathlib import Path
from uuid import uuid4
from fastapi import FastAPI, Depends, HTTPException, Response, Form, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session, selectinload
from sqlalchemy import select
from .config import settings
from .db import Base, engine, get_db, SessionLocal
from .models import User, BrandProfile, Reel, Scene, Publication, InstagramAccount
from .auth import hash_password, verify_password, token_for, current_user
import random
from .providers import MockContentProvider, GeminiContentProvider, OpenAICompatibleContentProvider, build_prompt, fallback_improved_prompt
from .state import move
from .render import render, finalize

Base.metadata.create_all(engine)

def ensure_reel_columns():
    if engine.dialect.name != "sqlite": return
    with engine.connect() as conn:
        cols={row[1] for row in conn.exec_driver_sql("PRAGMA table_info(reels)")}
        for col,ddl in [("genre","VARCHAR(40) DEFAULT 'Education'"),("user_prompt","TEXT DEFAULT ''"),("final_prompt","TEXT")]:
            if col not in cols: conn.exec_driver_sql(f"ALTER TABLE reels ADD COLUMN {col} {ddl}")
        conn.commit()
ensure_reel_columns()

def ensure_brand_columns():
    if engine.dialect.name != "sqlite": return
    with engine.connect() as conn:
        cols={row[1] for row in conn.exec_driver_sql("PRAGMA table_info(brand_profiles)")}
        for col,ddl in [("logo_path","TEXT"),("interests","TEXT DEFAULT ''"),("onboarded","BOOLEAN DEFAULT 0")]:
            if col not in cols: conn.exec_driver_sql(f"ALTER TABLE brand_profiles ADD COLUMN {col} {ddl}")
        conn.commit()
ensure_brand_columns()

app=FastAPI(title=settings.app_name)
app.mount("/static", StaticFiles(directory="static"), name="static")
Path(settings.storage_dir).mkdir(parents=True, exist_ok=True)
Path(settings.uploads_dir).mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=settings.uploads_dir), name="uploads")

@app.get("/")
def home(): return FileResponse("static/index.html")

@app.post("/api/register")
def register(response: Response, email: str=Form(), name: str=Form(), password: str=Form(), db: Session=Depends(get_db)):
    if db.scalar(select(User).where(User.email==email.lower())): raise HTTPException(409,"Email already registered")
    u=User(email=email.lower(),name=name,password_hash=hash_password(password)); db.add(u); db.commit(); db.refresh(u)
    response.set_cookie("access_token",token_for(u.id),httponly=True,secure=settings.cookie_secure,samesite="lax",max_age=604800)
    return {"id":u.id,"name":u.name}

@app.post("/api/login")
def login(response: Response, email: str=Form(), password: str=Form(), db: Session=Depends(get_db)):
    u=db.scalar(select(User).where(User.email==email.lower()))
    if not u or not verify_password(password,u.password_hash): raise HTTPException(401,"Invalid credentials")
    response.set_cookie("access_token",token_for(u.id),httponly=True,secure=settings.cookie_secure,samesite="lax",max_age=604800)
    return {"id":u.id,"name":u.name}

@app.post("/api/logout")
def logout(response: Response): response.delete_cookie("access_token"); return {"ok":True}

@app.get("/api/me")
def me(u=Depends(current_user)): return {"id":u.id,"name":u.name,"email":u.email}

@app.get("/api/brand")
def get_brand(u=Depends(current_user),db:Session=Depends(get_db)):
    p=db.scalar(select(BrandProfile).where(BrandProfile.user_id==u.id)); return profile_dict(p) if p else None

def profile_dict(p): return {c.name:getattr(p,c.name) for c in p.__table__.columns} if p else None

@app.post("/api/brand")
def save_brand(brand_name:str=Form(None),primary_genre:str=Form(None),target_audience:str=Form(None),country:str=Form(None),language:str=Form(None),tone:str=Form(None),objective:str=Form(None),preferred_duration:int=Form(None),topics_include:str=Form(None),topics_exclude:str=Form(None),u=Depends(current_user),db:Session=Depends(get_db)):
    p=db.scalar(select(BrandProfile).where(BrandProfile.user_id==u.id)) or BrandProfile(user_id=u.id)
    updates={k:v for k,v in locals().copy().items() if v is not None and k in {"brand_name","primary_genre","target_audience","country","language","tone","objective","preferred_duration","topics_include","topics_exclude"}}
    for k,v in updates.items(): setattr(p,k,v)
    db.add(p);db.commit();db.refresh(p);return profile_dict(p)

@app.post("/api/brand/logo")
async def upload_logo(file: UploadFile = None,u=Depends(current_user),db:Session=Depends(get_db)):
    p=db.scalar(select(BrandProfile).where(BrandProfile.user_id==u.id))
    if not p: raise HTTPException(400,"Create brand profile first")
    ext=Path(file.filename or "").suffix.lower()
    if ext not in {".png",".jpg",".jpeg",".webp"}: raise HTTPException(400,"Logo must be PNG, JPG or WEBP")
    updir=Path(settings.uploads_dir); updir.mkdir(parents=True,exist_ok=True)
    dest=updir/f"logo-{u.id}{ext}"
    data=await file.read()
    if len(data)>5_000_000: raise HTTPException(400,"Logo must be under 5 MB")
    dest.write_bytes(data)
    p.logo_path=str(dest);db.add(p);db.commit();db.refresh(p)
    return profile_dict(p)

SUGGESTIONS={
 "Education":["5 AI tools every student should know","How I learned coding in 30 days","Common mistakes beginners make in Excel","Study hacks that actually work"],
 "Business":["5 AI tools every small business should use","How to get your first 10 customers","Pricing mistakes that kill startups","Automate your business in one weekend"],
 "Comedy":["Things only programmers understand","POV: your first day at a startup","Types of coworkers everyone knows","Expectation vs reality: working from home"],
 "Fitness":["5 exercises you can do at your desk","What I eat in a day as a developer","Beginner mistakes at the gym","30-day plank challenge results"],
 "Food":["5-minute breakfast for busy mornings","Street food secrets revealed","Meal prep for a week on a budget","Restaurant dishes you can make at home"],
 "Lifestyle":["Morning routine of productive people","5 habits that changed my life","Declutter your desk in 10 minutes","Weekend reset routine"],
 "Custom":["Behind the scenes of my work","3 lessons from this month","Answering your top questions","My favorite tools right now"],
}

EFFECT_HINTS = ["letter by letter","letter-by-letter","animate","animation","explode","explosion",
                "blast","fire effect","3d","vfx","special effect","motion graphic","transition",
                "neon effect","particle","coming one by one","one by one"]

def needs_prompt_help(prompt:str) -> bool:
    low=(prompt or "").lower()
    return any(w in low for w in EFFECT_HINTS)

@app.post("/api/improve-prompt")
def improve_prompt(genre:str=Form("Education"),prompt:str=Form(...),u=Depends(current_user),db:Session=Depends(get_db)):
    p=db.scalar(select(BrandProfile).where(BrandProfile.user_id==u.id))
    improved=None
    try: improved=get_provider().improve_prompt(prompt,genre,p)
    except Exception: improved=None
    if not improved: improved=fallback_improved_prompt(prompt)
    return {"improved":improved}

PREF_MAP = {"interests":"primary_genre","audience":"target_audience","objective":"objective","style":"tone","language":"language"}

@app.get("/api/prefs")
def get_prefs(u=Depends(current_user),db:Session=Depends(get_db)):
    p=db.scalar(select(BrandProfile).where(BrandProfile.user_id==u.id))
    if not p: return {"onboarded":False}
    return {"onboarded":bool(p.onboarded),"interests":p.primary_genre,"audience":p.target_audience,
            "objective":p.objective,"style":p.tone,"language":p.language,"brand_name":p.brand_name}

@app.post("/api/prefs")
def save_prefs(interests:str=Form(None),audience:str=Form(None),objective:str=Form(None),style:str=Form(None),language:str=Form(None),brand_name:str=Form(None),u=Depends(current_user),db:Session=Depends(get_db)):
    p=db.scalar(select(BrandProfile).where(BrandProfile.user_id==u.id)) or BrandProfile(user_id=u.id,brand_name=brand_name or u.name)
    updates={"interests":interests,"audience":audience,"objective":objective,"style":style,"language":language,"brand_name":brand_name}
    for k,v in updates.items():
        if v: setattr(p,PREF_MAP[k],v[:250])
    p.onboarded=True
    db.add(p);db.commit();db.refresh(p)
    return {"ok":True,"onboarded":True}

ASSISTANT_SYSTEM = (
    "You are AutoReel AI's friendly assistant for beginners creating Instagram reels. "
    "The app turns an idea into a short vertical video: AI writes a 7-scene script (hook, points, CTA), "
    "generates cinematic backgrounds, adds big movie-style text, zoom motion, voiceover and music. "
    "Answer the user's message conversationally with practical reel ideas tailored to them. "
    "Give 3-5 concrete, specific reel ideas as lines starting with '- '. Keep the whole reply under 130 words. "
    "End with one short encouraging sentence. Plain text only, no markdown headers."
)

FALLBACK_IDEAS = {
    "restaurant":["Behind the scenes: your kitchen during rush hour","Signature dish in 15 seconds with sizzling close-ups","Meet the chef — 30-second story","Customer reaction compilation","5 dishes you must try here"],
    "business":["3 mistakes customers make before buying your product","Day in the life of a small business owner","How your product is made, step by step","Before vs after: real results","Answering the top 3 customer questions"],
    "motivat":["The 5am truth nobody shows you","What failing 100 times taught me","One habit that changed everything","A letter to you who's about to quit","30 days challenge: day 1"],
    "educat":["Explain [topic] in 30 seconds like I'm 5","3 myths about [topic] debunked","The beginner's roadmap to [topic]","Common mistakes everyone makes with [topic]","One trick that makes [topic] click"],
}

@app.post("/api/assistant")
def assistant(message:str=Form(...),u=Depends(current_user),db:Session=Depends(get_db)):
    p=db.scalar(select(BrandProfile).where(BrandProfile.user_id==u.id))
    ctx=""
    if p:
        ctx=f"User context — brand: {p.brand_name}; audience: {p.target_audience}; interests: {p.primary_genre}; tone: {p.tone}; language: {p.language}. "
    reply=None
    try:
        prov=get_provider()
        if isinstance(prov,OpenAICompatibleContentProvider):
            with prov.httpx.Client(timeout=60) as c:
                r=c.post(f"{prov.base_url}/chat/completions",headers={"Content-Type":"application/json",**({"Authorization":f"Bearer {prov.api_key}"} if prov.api_key else {})},
                         json={"model":prov.model,"messages":[{"role":"system","content":ASSISTANT_SYSTEM},{"role":"user","content":ctx+message}],"temperature":0.9})
            if r.status_code<400:
                reply=r.json()["choices"][0]["message"]["content"].strip()
        elif isinstance(prov,GeminiContentProvider):
            with prov.httpx.Client(timeout=60) as c:
                r=c.post(f"{prov.base_url}/models/{prov.model}:generateContent",params={"key":prov.api_key},
                         json={"systemInstruction":{"parts":[{"text":ASSISTANT_SYSTEM}]},"contents":[{"parts":[{"text":ctx+message}]}],"generationConfig":{"temperature":0.9}})
            if r.status_code<400:
                reply=r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception:
        reply=None
    if not reply:
        low=(message or "").lower()
        pool=None
        for k,ideas in FALLBACK_IDEAS.items():
            if k in low: pool=ideas;break
        if not pool:
            genre=(p.primary_genre if p else "Education") or "Education"
            pool=SUGGESTIONS.get(genre,SUGGESTIONS["Custom"])
        import random as _r
        ideas=_r.sample(pool,min(5,len(pool)))
        reply=(f"Here are some reel ideas that fit you:\n\n"+"\n".join(f"- {i}" for i in ideas)+
               f"\n\nType any of these into the generator and I'll turn it into a full reel. You've got this! 🚀")
    ideas=[l.lstrip("- ").strip() for l in reply.splitlines() if l.strip().startswith("-")]
    clean="\n".join(l for l in reply.splitlines() if not l.strip().startswith("-") and l.strip()).strip()
    return {"reply":clean,"ideas":ideas[:5]}

@app.get("/api/suggest")
def suggest(genre:str="Education",u=Depends(current_user),db:Session=Depends(get_db)):
    genre=(genre or "Custom").strip()[:40]
    p=db.scalar(select(BrandProfile).where(BrandProfile.user_id==u.id))
    ideas=None
    try: ideas=get_provider().suggest(genre,p)
    except Exception: ideas=None
    if not ideas:
        pool=SUGGESTIONS.get(genre,SUGGESTIONS["Custom"])
        ideas=random.sample(pool,min(4,len(pool)))
    return {"ideas":ideas[:4]}

def get_provider():
    if settings.ai_provider=="ollama":
        return OpenAICompatibleContentProvider(settings.ollama_base_url,settings.ollama_model,"ollama",False)
    if settings.ai_provider=="custom" and settings.custom_ai_base_url:
        return OpenAICompatibleContentProvider(settings.custom_ai_base_url,settings.custom_ai_model,settings.custom_ai_api_key,settings.custom_ai_json_mode)
    if settings.ai_provider=="gemini" and settings.gemini_api_key:
        return GeminiContentProvider(settings.gemini_api_key,settings.gemini_model)
    return MockContentProvider()

@app.get("/api/ai-status")
def ai_status():
    if settings.ai_provider=="ollama":
        return {"provider": f"ollama:{settings.ollama_model}"}
    if settings.ai_provider=="custom" and settings.custom_ai_base_url:
        return {"provider": f"custom:{settings.custom_ai_model or 'default'}"}
    if settings.ai_provider=="gemini" and settings.gemini_api_key:
        return {"provider": f"gemini:{settings.gemini_model}"}
    return {"provider": "mock"}

def _generate_in_background(reel_id:int):
    """Worker: runs AI generation + video render off the request path."""
    import threading
    db=SessionLocal()
    try:
        r=db.get(Reel,reel_id)
        if r is None: return
        p=db.scalar(select(BrandProfile).where(BrandProfile.user_id==r.user_id))
        try:
            data=get_provider().generate(p,genre=r.genre,user_prompt=r.user_prompt)
        except ValueError as e:
            r.status="AI_FAILED";r.hook=f"AI error: {str(e)[:180]}";db.commit();return
        except Exception:
            r.status="AI_FAILED";r.hook="AI provider request failed";db.commit();return
        for k in ["topic","hook","title","script","caption","hashtags","cover_text","cta","quality_score"]:
            setattr(r,k,data[k])
        move(r,"SCRIPT_GENERATED")
        for i,(h,v,d) in enumerate(data["scenes"],1): db.add(Scene(reel_id=r.id,scene_number=i,headline=h,voiceover_text=v,duration=d))
        move(r,"ASSETS_READY");move(r,"RENDERING");db.commit()
        try:
            r.video_path=render(r,p);move(r,"RENDERED");db.commit()
            try: finalize(r, language=(p.language if p else None))  # voiceover + music; silent video kept on failure
            except Exception: pass
            move(r,"QUALITY_CHECKING");move(r,"AWAITING_APPROVAL")
        except Exception:
            r.status="RENDER_FAILED"
        db.commit()
    except Exception:
        try:
            db.rollback();r=db.get(Reel,reel_id)
            if r is not None and r.status=="GENERATING": r.status="AI_FAILED";db.commit()
        except Exception: pass
    finally:
        db.close()

@app.post("/api/reels/generate")
def generate(genre:str=Form("Education"),user_prompt:str=Form(""),u=Depends(current_user),db:Session=Depends(get_db)):
    p=db.scalar(select(BrandProfile).where(BrandProfile.user_id==u.id))
    if not p: raise HTTPException(400,"Create brand profile first")
    genre=(genre or "Education").strip()[:40] or "Education"
    brief=(user_prompt or "").strip() or f"AI tips for {p.target_audience}"
    r=Reel(user_id=u.id,genre=genre,user_prompt=user_prompt,final_prompt=build_prompt(p,genre=genre,user_prompt=user_prompt),duration=p.preferred_duration,
           topic=brief[:255],hook="Generating…",title=(brief[:100] or "Your reel"),script="",caption="",hashtags="",
           cover_text=brief[:60],cta="",quality_score=0)
    r.status="GENERATING"
    db.add(r);db.commit();db.refresh(r)
    import threading
    threading.Thread(target=_generate_in_background,args=(r.id,),daemon=True).start()
    return reel_dict(r)

def fetch_reel(db,rid,uid):
    r=db.scalar(select(Reel).options(selectinload(Reel.scenes)).where(Reel.id==rid,Reel.user_id==uid))
    if not r: raise HTTPException(404,"Reel not found")
    return r

def reel_dict(r):
    return {"id":r.id,"genre":r.genre or "Education","user_prompt":r.user_prompt or "","final_prompt":r.final_prompt or "","topic":r.topic,"hook":r.hook,"title":r.title,"script":r.script,"caption":r.caption,"hashtags":r.hashtags,"cover_text":r.cover_text,"cta":r.cta,"duration":r.duration,"quality_score":r.quality_score,"status":r.status,"scheduled_at":r.scheduled_at.isoformat() if r.scheduled_at else None,"video_url":f"/api/reels/{r.id}/video" if r.video_path else None,"scenes":[{"id":s.id,"scene_number":s.scene_number,"headline":s.headline,"voiceover_text":s.voiceover_text,"duration":s.duration} for s in r.scenes]}

@app.get("/api/reels")
def list_reels(u=Depends(current_user),db:Session=Depends(get_db)):
    rows=db.scalars(select(Reel).options(selectinload(Reel.scenes)).where(Reel.user_id==u.id).order_by(Reel.id.desc())).all();return [reel_dict(x) for x in rows]

@app.get("/api/reels/{rid}")
def get_reel(rid:int,u=Depends(current_user),db:Session=Depends(get_db)): return reel_dict(fetch_reel(db,rid,u.id))

@app.delete("/api/reels/{rid}")
def delete_reel(rid:int,u=Depends(current_user),db:Session=Depends(get_db)):
    r=fetch_reel(db,rid,u.id)
    if r.video_path:
        try: Path(r.video_path).unlink(missing_ok=True)
        except OSError: pass
    db.delete(r); db.commit()
    return {"ok":True}

@app.get("/api/reels/{rid}/video")
def video(rid:int,u=Depends(current_user),db:Session=Depends(get_db)):
    r=fetch_reel(db,rid,u.id)
    if not r.video_path or not Path(r.video_path).exists(): raise HTTPException(404,"Video unavailable")
    return FileResponse(r.video_path,media_type="video/mp4",filename=f"autoreel-{rid}.mp4")

@app.post("/api/reels/{rid}/approve")
def approve(rid:int,u=Depends(current_user),db:Session=Depends(get_db)):
    r=fetch_reel(db,rid,u.id)
    try: move(r,"APPROVED")
    except ValueError as e: raise HTTPException(409,str(e))
    db.commit();return reel_dict(r)

@app.post("/api/reels/{rid}/schedule")
def schedule(rid:int,scheduled_at:str=Form(),u=Depends(current_user),db:Session=Depends(get_db)):
    r=fetch_reel(db,rid,u.id)
    try: dt=datetime.fromisoformat(scheduled_at); move(r,"SCHEDULED")
    except (ValueError,TypeError) as e: raise HTTPException(400,str(e))
    r.scheduled_at=dt;db.commit();return reel_dict(r)

@app.post("/api/reels/{rid}/publish")
def publish(rid:int,u=Depends(current_user),db:Session=Depends(get_db)):
    r=fetch_reel(db,rid,u.id)
    if r.status not in {"APPROVED","SCHEDULED"}: raise HTTPException(409,"Approve the Reel first")
    existing=db.scalar(select(Publication).where(Publication.reel_id==r.id))
    if existing: return {"status":existing.status,"message":"Existing publication returned; duplicate prevented"}
    pub=Publication(reel_id=r.id,idempotency_key=str(uuid4()),status="DRY_RUN" if not settings.instagram_publish_enabled else "PENDING")
    db.add(pub)
    if not settings.instagram_publish_enabled:
        db.commit();return {"status":"DRY_RUN","message":"Publishing is safely disabled. Configure Meta OAuth and enable production publishing."}
    raise HTTPException(501,"Complete Meta OAuth connection and production media hosting before enabling this route")

