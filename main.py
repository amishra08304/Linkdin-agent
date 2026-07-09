from fastapi import FastAPI, BackgroundTasks, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from pydantic import BaseModel
import os
import threading
import database
import scraper
import llm_agent

app = FastAPI(title="Lumina: LinkedIn Job Agent")

# Global status tracking
scraping_status = {
    "is_scraping": False,
    "current_keyword": "",
    "current_location": "",
    "jobs_found": 0,
    "logs": []
}

session_status = {
    "is_running": False,
    "logs": []
}

def log_scrape_message(msg):
    print(msg)
    scraping_status["logs"].append(msg)
    if len(scraping_status["logs"]) > 100:
        scraping_status["logs"].pop(0)

# Pydantic schemas for requests
class SettingsRequest(BaseModel):
    gemini_api_key: str
    resume_text: str
    search_keywords: str
    search_location: str
    scrape_mode: str

class ScrapeRequest(BaseModel):
    keywords: str
    location: str
    limit: int = 10

class StatusUpdateRequest(BaseModel):
    status: str

# Ensure database is initialized
database.init_db()

# Serve Frontend
static_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
if not os.path.exists(static_dir):
    os.makedirs(static_dir)

@app.get("/")
def read_root():
    index_path = os.path.join(static_dir, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return HTMLResponse("<h2>Welcome to Lumina! Front-end static files are being generated.</h2>")

# API Endpoints
@app.get("/api/settings")
def get_settings():
    return database.get_settings()

@app.post("/api/settings")
def update_settings(req: SettingsRequest):
    database.save_settings(
        gemini_api_key=req.gemini_api_key,
        resume_text=req.resume_text,
        search_keywords=req.search_keywords,
        search_location=req.search_location,
        scrape_mode=req.scrape_mode
    )
    return {"status": "success", "message": "Settings updated successfully."}

@app.get("/api/jobs")
def get_jobs(status: str = None, min_score: int = None):
    return database.get_jobs(status_filter=status, min_score=min_score)

@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    job = database.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job

@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: str):
    database.delete_job(job_id)
    return {"status": "success", "message": "Job deleted."}

@app.patch("/api/jobs/{job_id}/status")
def update_job_status(job_id: str, req: StatusUpdateRequest):
    valid_statuses = ['scraped', 'to_apply', 'applied', 'interviewing', 'offer', 'rejected']
    if req.status not in valid_statuses:
        raise HTTPException(status_code=400, detail="Invalid status")
    database.update_job_status(job_id, req.status)
    return {"status": "success", "message": f"Job status updated to {req.status}."}

# Scraper Thread Runners
def start_scraper_thread(keywords, location, limit, mode):
    global scraping_status
    scraping_status["is_scraping"] = True
    scraping_status["current_keyword"] = keywords
    scraping_status["current_location"] = location
    scraping_status["jobs_found"] = 0
    scraping_status["logs"] = []
    
    import asyncio
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    log_scrape_message("Playwright environment initializing...")
    try:
        if mode == "session":
            log_scrape_message("Running in Logged-In Session mode...")
            jobs = loop.run_until_complete(
                scraper.scrape_jobs_session(keywords, location, limit)
            )
        else:
            log_scrape_message("Running in Guest (No-Login) mode...")
            jobs = loop.run_until_complete(
                scraper.scrape_jobs_guest(keywords, location, limit)
            )
        scraping_status["jobs_found"] = len(jobs)
        log_scrape_message("Scraping workflow completed successfully.")
    except Exception as e:
        log_scrape_message(f"Scraper encountered error: {str(e)}")
    finally:
        scraping_status["is_scraping"] = False
        loop.close()

@app.post("/api/jobs/scrape")
def trigger_scrape(req: ScrapeRequest, background_tasks: BackgroundTasks):
    global scraping_status
    if scraping_status["is_scraping"]:
        return {"status": "error", "message": "Scraper is already running."}
        
    settings = database.get_settings()
    mode = settings.get("scrape_mode", "guest")
    
    # Run in thread instead of standard background_task to fully isolate Playwright event loop
    thread = threading.Thread(
        target=start_scraper_thread,
        args=(req.keywords, req.location, req.limit, mode)
    )
    thread.daemon = True
    thread.start()
    
    return {"status": "success", "message": "Scraper started in background."}

@app.get("/api/jobs/scrape/status")
def get_scrape_status():
    return scraping_status

# Session Setup Thread Runners
def start_session_setup_thread():
    global session_status
    session_status["is_running"] = True
    session_status["logs"] = ["Launching LinkedIn headful browser window..."]
    
    import asyncio
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    try:
        loop.run_until_complete(scraper.run_logged_in_session())
        session_status["logs"].append("Login verification success. Session saved locally.")
    except Exception as e:
        session_status["logs"].append(f"Authentication failed: {str(e)}")
    finally:
        session_status["is_running"] = False
        loop.close()

@app.post("/api/settings/session")
def trigger_session_setup():
    global session_status
    if session_status["is_running"]:
        return {"status": "error", "message": "Authentication window is already open."}
        
    thread = threading.Thread(target=start_session_setup_thread)
    thread.daemon = True
    thread.start()
    
    return {"status": "success", "message": "Session setup launched."}

@app.get("/api/settings/session/status")
def get_session_status():
    return session_status

# LLM Operations
@app.post("/api/jobs/{job_id}/analyze")
def analyze_job(job_id: str):
    try:
        analysis = llm_agent.analyze_job_match(job_id)
        return {"status": "success", "data": analysis}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/jobs/{job_id}/generate")
def generate_job_outreach(job_id: str):
    try:
        outreach = llm_agent.generate_outreach_and_cover_letter(job_id)
        return {"status": "success", "data": outreach}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

# Mount static directory for JS, CSS, images, etc.
app.mount("/static", StaticFiles(directory=static_dir), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
