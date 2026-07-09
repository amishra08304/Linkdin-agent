import streamlit as st
import threading
import time
import json
import os
import pandas as pd

# Core imports
import database
import scraper
import llm_agent

# Initialize database
database.init_db()

# Page config
st.set_page_config(
    page_title="Lumina - AI LinkedIn Job Agent",
    page_icon="✨",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Global states for background threads (shared across sessions)
class ScraperState:
    is_scraping = False
    current_keyword = ""
    current_location = ""
    jobs_found = 0
    logs = []
    
    @classmethod
    def log(cls, msg):
        cls.logs.append(msg)
        if len(cls.logs) > 100:
            cls.logs.pop(0)

class SessionAuthState:
    is_running = False
    logs = []
    
    @classmethod
    def log(cls, msg):
        cls.logs.append(msg)
        if len(cls.logs) > 100:
            cls.logs.pop(0)

# Custom Glassmorphism CSS injection
st.markdown("""
<style>
    /* Main Layout */
    .stApp {
        background:
            radial-gradient(circle at top left, rgba(99, 102, 241, 0.22), transparent 25%),
            radial-gradient(circle at bottom right, rgba(16, 185, 129, 0.16), transparent 22%),
            #060816 !important;
        color: #f8fafc !important;
    }

    /* Sidebar */
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, rgba(13, 15, 25, 0.98), rgba(8, 10, 18, 0.96)) !important;
        border-right: 1px solid rgba(255, 255, 255, 0.08) !important;
        box-shadow: 4px 0 24px rgba(0, 0, 0, 0.2);
    }

    /* Glassmorphic cards styling */
    .glass-card {
        background: linear-gradient(135deg, rgba(25, 28, 41, 0.92), rgba(12, 14, 24, 0.82));
        backdrop-filter: blur(22px);
        -webkit-backdrop-filter: blur(22px);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 18px;
        padding: 24px;
        margin-bottom: 20px;
        box-shadow: 0 10px 30px rgba(0, 0, 0, 0.24);
    }

    .glass-metric {
        background: linear-gradient(135deg, rgba(25, 28, 41, 0.95), rgba(12, 14, 24, 0.82));
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 16px;
        padding: 20px;
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 10px;
        box-shadow: inset 0 1px 0 rgba(255,255,255,0.04);
    }

    .hero-banner {
        background: linear-gradient(135deg, rgba(99, 102, 241, 0.24), rgba(16, 185, 129, 0.12));
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 22px;
        padding: 24px;
        margin-bottom: 20px;
        box-shadow: 0 12px 35px rgba(0, 0, 0, 0.2);
    }

    .info-pill {
        display: inline-block;
        padding: 6px 12px;
        border-radius: 999px;
        background: rgba(255, 255, 255, 0.12);
        color: #c7d2fe;
        font-size: 12px;
        font-weight: 700;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        margin-bottom: 8px;
    }

    .metric-val {
        font-size: 28px;
        font-weight: 800;
        margin: 0;
        color: #ffffff;
    }

    .metric-lbl {
        font-size: 12px;
        color: rgba(255, 255, 255, 0.65);
        text-transform: uppercase;
        letter-spacing: 0.5px;
        margin-bottom: 6px;
    }

    /* Custom buttons */
    .stButton > button {
        background: linear-gradient(135deg, #6366f1, #4f46e5) !important;
        color: white !important;
        border-radius: 10px !important;
        border: none !important;
        font-weight: 700 !important;
        padding: 0.65rem 1.2rem !important;
        transition: all 0.25s ease !important;
        width: 100%;
        box-shadow: 0 8px 20px rgba(99, 102, 241, 0.25) !important;
    }

    .stButton > button:hover {
        box-shadow: 0 10px 24px rgba(99, 102, 241, 0.35) !important;
        transform: translateY(-2px) !important;
        background: linear-gradient(135deg, #818cf8, #4338ca) !important;
    }

    .stButton > button:active {
        transform: translateY(0px) !important;
    }

    /* Textareas and inputs */
    textarea, input, select {
        background-color: rgba(0, 0, 0, 0.2) !important;
        border: 1px solid rgba(255, 255, 255, 0.08) !important;
        color: white !important;
        border-radius: 10px !important;
    }

    /* Badges */
    .badge {
        padding: 3px 8px;
        border-radius: 4px;
        font-size: 11px;
        font-weight: 700;
        display: inline-block;
    }
    .badge-high { background: rgba(16, 185, 129, 0.15); color: #10b981; }
    .badge-med { background: rgba(245, 158, 11, 0.15); color: #f59e0b; }
    .badge-low { background: rgba(239, 68, 68, 0.15); color: #ef4444; }
    .badge-none { background: rgba(255, 255, 255, 0.05); color: rgba(255, 255, 255, 0.4); }
</style>
""", unsafe_allow_html=True)

# Threads background run helpers
def run_scraper_background(keywords, location, limit, mode):
    import asyncio
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    ScraperState.is_scraping = True
    ScraperState.current_keyword = keywords
    ScraperState.current_location = location
    ScraperState.jobs_found = 0
    ScraperState.logs = []
    
    ScraperState.log("Scraping task queued. Booting browser context...")
    try:
        if mode == "session":
            ScraperState.log("Running in Saved Session mode...")
            jobs = loop.run_until_complete(
                scraper.scrape_jobs_session(keywords, location, limit)
            )
        else:
            ScraperState.log("Running in Guest mode (public crawl)...")
            jobs = loop.run_until_complete(
                scraper.scrape_jobs_guest(keywords, location, limit)
            )
        ScraperState.jobs_found = len(jobs)
        ScraperState.log(f"Crawling complete. Saved {len(jobs)} jobs to local SQLite DB.")
    except Exception as e:
        ScraperState.log(f"Error during scrape: {str(e)}")
    finally:
        ScraperState.is_scraping = False
        loop.close()

def run_auth_background():
    import asyncio
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    SessionAuthState.is_running = True
    SessionAuthState.logs = ["Opening headful authentication browser. Look at your desktop..."]
    try:
        loop.run_until_complete(scraper.run_logged_in_session())
        SessionAuthState.log("Authentication successful! Cookies saved.")
    except Exception as e:
        SessionAuthState.log(f"Authentication failed: {str(e)}")
    finally:
        SessionAuthState.is_running = False
        loop.close()

# Sidebar Setup
with st.sidebar:
    st.markdown("<h2 style='text-align: center; color: #6366f1; font-weight:800; margin-bottom: 2px;'>✨ Lumina.</h2>", unsafe_allow_html=True)
    st.markdown("<p style='text-align: center; font-size: 11px; color: rgba(255,255,255,0.4); margin-bottom: 25px;'>AI LinkedIn Job Agent</p>", unsafe_allow_html=True)
    
    menu = st.radio(
        "Navigation",
        ["Dashboard", "Job Finder", "Match Board", "Pipeline", "Settings"],
        label_visibility="collapsed"
    )
    
    st.markdown("<hr style='border-color: rgba(255,255,255,0.08); margin: 30px 0;'>", unsafe_allow_html=True)
    
    # Quick indicator
    settings = database.get_settings()
    has_key = "Configured" if settings.get("gemini_api_key") else "Missing Key"
    key_color = "#10b981" if settings.get("gemini_api_key") else "#ef4444"
    st.markdown(f"""
    <div style='background: rgba(255,255,255,0.02); border: 1px solid rgba(255,255,255,0.08); border-radius: 8px; padding: 12px;'>
        <span style='font-size:11px; color: rgba(255,255,255,0.4); display:block;'>Gemini Engine</span>
        <span style='font-size:13px; font-weight:bold; color: {key_color};'>● {has_key}</span>
    </div>
    """, unsafe_allow_html=True)

# Navigation screens
if menu == "Dashboard":
    settings = database.get_settings()
    gemini_ready = bool((settings.get("gemini_api_key") or "").strip())
    if gemini_ready:
        try:
            llm_agent.get_gemini_client(settings.get("gemini_api_key"))
        except Exception:
            gemini_ready = False

    st.markdown(f"""
    <div class="hero-banner">
        <div class="info-pill">✨ AI-powered hiring workspace</div>
        <h2 style="margin: 0 0 8px 0; font-size: 28px;">Your next opportunity, organized beautifully.</h2>
        <p style="margin: 0; color: rgba(248,250,252,0.78); max-width: 720px;">
            Track job leads, review AI match insights, and move faster from discovery to application in one polished workspace.
        </p>
        <div style="margin-top: 14px;">
            <span style="display: inline-block; padding: 6px 12px; border-radius: 999px; background: {'rgba(16, 185, 129, 0.16)' if gemini_ready else 'rgba(239, 68, 68, 0.16)'}; color: {'#10b981' if gemini_ready else '#ef4444'}; font-size: 12px; font-weight: 700; letter-spacing: 0.08em; text-transform: uppercase;">
                {'● Gemini Connected' if gemini_ready else '● Gemini Not Connected'}
            </span>
        </div>
    </div>
    """, unsafe_allow_html=True)

    jobs = database.get_jobs()
    analyzed = [j for j in jobs if j["match_score"] is not None]
    strong = [j for j in jobs if j["match_score"] is not None and j["match_score"] >= 80]
    active = [j for j in jobs if j["status"] in ["applied", "interviewing", "offer"]]
    
    # Metric cards row
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.markdown(f"""
        <div class="glass-metric">
            <div>
                <div class="metric-lbl">Total Jobs Found</div>
                <div class="metric-val">{len(jobs)}</div>
            </div>
            <div style="font-size:24px;">💼</div>
        </div>
        """, unsafe_allow_html=True)
    with col2:
        st.markdown(f"""
        <div class="glass-metric">
            <div>
                <div class="metric-lbl">AI Analyzed</div>
                <div class="metric-val">{len(analyzed)}</div>
            </div>
            <div style="font-size:24px;">✨</div>
        </div>
        """, unsafe_allow_html=True)
    with col3:
        st.markdown(f"""
        <div class="glass-metric">
            <div>
                <div class="metric-lbl">Strong Matches</div>
                <div class="metric-val">{len(strong)}</div>
            </div>
            <div style="font-size:24px;">🔥</div>
        </div>
        """, unsafe_allow_html=True)
    with col4:
        st.markdown(f"""
        <div class="glass-metric">
            <div>
                <div class="metric-lbl">Active Applications</div>
                <div class="metric-val">{len(active)}</div>
            </div>
            <div style="font-size:24px;">🎯</div>
        </div>
        """, unsafe_allow_html=True)
        
    st.markdown("<br>", unsafe_allow_html=True)
    
    pcol1, pcol2 = st.columns(2)
    with pcol1:
        st.subheader("Match Distribution")
        if len(analyzed) == 0:
            st.info("No analyzed jobs yet. Complete a search and analyze a job on the Match Board to build statistics.")
        else:
            # Group into buckets
            buckets = {
                "<50% Match": 0,
                "50-69% Match": 0,
                "70-79% Match": 0,
                "80%+ Match": 0
            }
            for j in analyzed:
                score = j["match_score"]
                if score < 50: buckets["<50% Match"] += 1
                elif score < 70: buckets["50-69% Match"] += 1
                elif score < 80: buckets["70-79% Match"] += 1
                else: buckets["80%+ Match"] += 1
                
            chart_df = pd.DataFrame(list(buckets.items()), columns=["Range", "Count"])
            st.bar_chart(chart_df.set_index("Range"), color="#6366f1")
            
    with pcol2:
        st.subheader("Top Matches")
        if len(analyzed) == 0:
            st.info("No job matches analyzed yet.")
        else:
            top_jobs = sorted(analyzed, key=lambda x: x["match_score"], reverse=True)[:5]
            for tj in top_jobs:
                st.markdown(f"""
                <div style="padding: 12px; background: rgba(255,255,255,0.02); border: 1px solid rgba(255,255,255,0.08); border-radius: 8px; margin-bottom: 8px; display: flex; justify-content: space-between; align-items: center;">
                    <div>
                        <strong style="font-size: 14px; display:block;">{tj['title']}</strong>
                        <span style="font-size:12px; color: rgba(255,255,255,0.6);">{tj['company']}</span>
                    </div>
                    <span style="font-weight: 800; color: #10b981; font-size:15px;">{tj['match_score']}%</span>
                </div>
                """, unsafe_allow_html=True)

elif menu == "Job Finder":
    st.title("Job Finder")
    
    jcol1, jcol2 = st.columns([1, 2])
    with jcol1:
        st.markdown("<div class='glass-card'>", unsafe_allow_html=True)
        st.subheader("Scraper Control")
        
        # Load defaults
        settings = database.get_settings()
        default_kw = settings.get("search_keywords") or ""
        default_loc = settings.get("search_location") or ""
        
        kw_input = st.text_input("Keywords", value=default_kw, placeholder="e.g. React Developer")
        loc_input = st.text_input("Location", value=default_loc, placeholder="e.g. Remote, San Francisco")
        limit_input = st.number_input("Max Jobs", min_value=1, max_value=50, value=10)
        
        submit_btn = st.button("Start Scraper", disabled=ScraperState.is_scraping)
        
        if submit_btn and kw_input and loc_input:
            # Save defaults
            database.save_settings(
                gemini_api_key=settings.get("gemini_api_key") or "",
                resume_text=settings.get("resume_text") or "",
                search_keywords=kw_input,
                search_location=loc_input,
                scrape_mode=settings.get("scrape_mode") or "guest"
            )
            # Run background thread
            thread = threading.Thread(
                target=run_scraper_background,
                args=(kw_input, loc_input, limit_input, settings.get("scrape_mode", "guest"))
            )
            thread.daemon = True
            thread.start()
            st.success("Scraper task launched successfully!")
            time.sleep(0.5)
            st.rerun()
            
        st.markdown("</div>", unsafe_allow_html=True)
        
    with jcol2:
        st.subheader("Scraper Terminal Logs")
        
        # Determine status badge
        badge_text = "RUNNING" if ScraperState.is_scraping else "IDLE"
        badge_color = "#3b82f6" if ScraperState.is_scraping else "rgba(255,255,255,0.2)"
        
        st.markdown(f"""
        <div style="background: #06070b; border: 1px solid rgba(255,255,255,0.05); border-radius: 8px; padding: 12px; margin-bottom: 12px; display:flex; justify-content:space-between; align-items:center;">
            <span style="font-family:monospace; font-size:11px; color:rgba(255,255,255,0.4);">CRAWLER TERMINAL LOGS</span>
            <span style="background:{badge_color}; color:white; font-size:10px; font-weight:bold; padding:2px 8px; border-radius:4px;">{badge_text}</span>
        </div>
        """, unsafe_allow_html=True)
        
        log_box = st.empty()
        
        # Continuous polling UI refresh loop if scraping
        if ScraperState.is_scraping:
            while ScraperState.is_scraping:
                log_box.code("\n".join(f"> {line}" for line in ScraperState.logs) or "> Init...", language="bash")
                time.sleep(1)
            st.rerun()
        else:
            log_box.code("\n".join(f"> {line}" for line in ScraperState.logs) or "> Terminal IDLE. Ready for crawling task.", language="bash")

elif menu == "Match Board":
    st.title("Match Board")
    
    # Filter controls
    fcol1, fcol2, fcol3 = st.columns([1, 1, 1])
    with fcol1:
        status_filter = st.selectbox("Status Filter", ["All", "scraped", "to_apply", "applied", "interviewing", "offer", "rejected"])
    with fcol2:
        score_filter = st.slider("Min Match Score", 0, 100, 0)
    with fcol3:
        st.markdown("<br>", unsafe_allow_html=True)
        if st.button("Clear Filters"):
            st.rerun()
            
    # Load jobs
    sf = None if status_filter == "All" else status_filter
    jobs = database.get_jobs(status_filter=sf, min_score=score_filter if score_filter > 0 else None)
    
    if len(jobs) == 0:
        st.info("No jobs found matching your filters. Go to Job Finder to scrape listings.")
    else:
        # Check if job is selected
        if "selected_job_id" not in st.session_state:
            st.session_state.selected_job_id = None
            
        lcol, rcol = st.columns([1.1, 1.9] if st.session_state.selected_job_id else [1, 0.001])
        
        with lcol:
            st.subheader("Scraped Listings")
            for job in jobs:
                # Score class indicator
                score = job["match_score"]
                if score is not None:
                    badge_class = "badge-high" if score >= 80 else ("badge-med" if score >= 50 else "badge-low")
                    score_text = f"{score}% Match"
                else:
                    badge_class = "badge-none"
                    score_text = "Unanalyzed"
                    
                selected_border = "border: 2px solid #6366f1;" if st.session_state.selected_job_id == job["id"] else "border: 1px solid rgba(255,255,255,0.08);"
                
                # Render custom layout
                card_html = f"""
                <div style="background: rgba(25, 28, 41, 0.45); backdrop-filter: blur(20px); border-radius: 10px; padding: 16px; margin-bottom: 12px; {selected_border} cursor: pointer;">
                    <span style="font-size: 11px; font-weight: bold; color: #6366f1; text-transform: uppercase;">{job['company']}</span>
                    <h4 style="margin: 4px 0; font-size:15px; color:white; font-weight:700;">{job['title']}</h4>
                    <span style="font-size:12px; color: rgba(255,255,255,0.6); display:block; margin-bottom:10px;">📍 {job['location'] or 'Not Specified'}</span>
                    <div style="display:flex; justify-content:space-between; align-items:center;">
                        <span class="badge {badge_class}">{score_text}</span>
                    </div>
                </div>
                """
                st.markdown(card_html, unsafe_allow_html=True)
                
                ccol1, ccol2 = st.columns([3, 1])
                with ccol1:
                    if st.button("Details", key=f"det-{job['id']}"):
                        st.session_state.selected_job_id = job["id"]
                        st.rerun()
                with ccol2:
                    if st.button("🗑️", key=f"del-{job['id']}"):
                        database.delete_job(job["id"])
                        if st.session_state.selected_job_id == job["id"]:
                            st.session_state.selected_job_id = None
                        st.success("Deleted")
                        time.sleep(0.5)
                        st.rerun()
                        
        with rcol:
            if st.session_state.selected_job_id:
                job_data = database.get_job(st.session_state.selected_job_id)
                if not job_data:
                    st.session_state.selected_job_id = None
                    st.rerun()
                    
                st.markdown("<div class='glass-card'>", unsafe_allow_html=True)
                
                # Details Header
                st.markdown(f"<span style='color: #6366f1; font-weight: bold;'>{job_data['company']}</span>", unsafe_allow_html=True)
                st.title(job_data['title'])
                st.markdown(f"📍 {job_data['location'] or 'Not Specified'} | [View job post on LinkedIn]({job_data['link']})", unsafe_allow_html=True)
                st.markdown("<hr style='border-color: rgba(255,255,255,0.08);'>", unsafe_allow_html=True)
                
                # Split details into 2 tabs: Analysis, Details & Descriptions
                detail_tabs = st.tabs(["AI Evaluation", "Job Description"])
                
                with detail_tabs[0]:
                    # Check if score details exist
                    if job_data["match_score"] is not None:
                        score = job_data["match_score"]
                        score_color = "#10b981" if score >= 80 else ("#f59e0b" if score >= 50 else "#ef4444")
                        
                        st.markdown(f"""
                        <div style="background: rgba(255,255,255,0.02); border: 1px solid rgba(255,255,255,0.08); border-radius: 12px; padding: 20px; text-align: center; margin-bottom: 24px;">
                            <span style="font-size: 13px; color: rgba(255,255,255,0.6); display:block; margin-bottom:4px;">Gemini Match Rating</span>
                            <span style="font-size: 40px; font-weight: 800; color: {score_color};">{score}%</span>
                        </div>
                        """, unsafe_allow_html=True)
                        
                        # Load JSON analysis
                        try:
                            analysis_data = json.loads(job_data["match_analysis"])
                            
                            st.subheader("Matching Strengths (Pros)")
                            for p in analysis_data["pros"]:
                                st.markdown(f"✅ {p}")
                                
                            st.subheader("Development Gaps (Gaps)")
                            for g in analysis_data["gaps"]:
                                st.markdown(f"⚠️ {g}")
                                
                            st.subheader("AI Recommendation")
                            st.info(analysis_data["recommendation"])
                            
                            st.markdown("<hr style='border-color: rgba(255,255,255,0.08); margin: 20px 0;'>", unsafe_allow_html=True)
                            
                            # Generation Box
                            st.subheader("Outreach Materials")
                            if job_data["cover_letter"]:
                                outreach_data = json.loads(job_data["outreach_message"] or "{}")
                                gen_tab_objs = st.tabs(["Cover Letter", "LinkedIn Request Note", "InMail Outreach"])
                                
                                with gen_tab_objs[0]:
                                    st.text_area("Custom Cover Letter", value=job_data["cover_letter"], height=250)
                                with gen_tab_objs[1]:
                                    st.text_area("Connection Request Message (Under 300 Chars)", value=outreach_data.get("connection_note", ""), height=120)
                                with gen_tab_objs[2]:
                                    st.text_area("InMail Recruiter outreach", value=outreach_data.get("inmail_message", ""), height=200)
                            else:
                                if st.button("✨ Generate Outreach Materials"):
                                    with st.spinner("Writing custom materials using your resume..."):
                                        llm_agent.generate_outreach_and_cover_letter(job_data["id"])
                                    st.success("Tailored documents generated successfully!")
                                    time.sleep(0.5)
                                    st.rerun()
                                    
                        except Exception as parse_err:
                            st.error(f"Error parsing analysis JSON: {parse_err}")
                    else:
                        st.info("Compare this job posting to your profile to generate matchmaking data.")
                        if st.button("✨ Analyze with Gemini"):
                            with st.spinner("Performing LLM audit of job requirements against your resume..."):
                                llm_agent.analyze_job_match(job_data["id"])
                            st.success("Analysis complete!")
                            time.sleep(0.5)
                            st.rerun()
                            
                with detail_tabs[1]:
                    st.text_area("Job Details Description", value=job_data["description"] or "No description details available.", height=400, disabled=True)
                    
                st.markdown("</div>", unsafe_allow_html=True)

elif menu == "Pipeline":
    st.title("Pipeline Funnel")
    
    statuses = ["scraped", "to_apply", "applied", "interviewing", "offer", "rejected"]
    status_titles = {
        "scraped": "Scraped 📁",
        "to_apply": "To Apply 📝",
        "applied": "Applied 📤",
        "interviewing": "Interviewing 💬",
        "offer": "Offers 🎉",
        "rejected": "Archived 📁"
    }
    
    cols = st.columns(6)
    
    jobs = database.get_jobs()
    
    for i, status in enumerate(statuses):
        with cols[i]:
            st.markdown(f"""
            <div style="background: rgba(25, 28, 41, 0.25); border: 1px solid rgba(255, 255, 255, 0.08); border-radius: 8px; padding: 12px; min-height: 500px;">
                <div style="display:flex; justify-content:space-between; align-items:center; border-bottom: 1px solid rgba(255,255,255,0.05); padding-bottom: 8px; margin-bottom: 12px;">
                    <span style="font-size:12px; font-weight:bold; text-transform:uppercase;">{status_titles[status]}</span>
                    <span style="font-size:10px; background:rgba(255,255,255,0.08); padding:1px 6px; border-radius:10px;">{len([j for j in jobs if j['status'] == status])}</span>
                </div>
            """, unsafe_allow_html=True)
            
            status_jobs = [j for j in jobs if j["status"] == status]
            
            for sj in status_jobs:
                st.markdown(f"""
                <div style="background: rgba(25, 28, 41, 0.45); border: 1px solid rgba(255,255,255,0.08); border-radius: 6px; padding: 10px; margin-bottom: 8px;">
                    <h5 style="margin: 0 0 4px 0; font-size:13px; font-weight:700;">{sj['title']}</h5>
                    <span style="font-size:11px; color: rgba(255,255,255,0.6); display:block; margin-bottom:6px;">{sj['company']}</span>
                </div>
                """, unsafe_allow_html=True)
                
                # Selectbox to change status instantly
                new_status = st.selectbox(
                    "Move to", 
                    options=statuses, 
                    index=statuses.index(status), 
                    key=f"pipe-move-{sj['id']}",
                    label_visibility="collapsed"
                )
                if new_status != status:
                    database.update_job_status(sj["id"], new_status)
                    st.success("Moved!")
                    time.sleep(0.5)
                    st.rerun()
            
            st.markdown("</div>", unsafe_allow_html=True)

elif menu == "Settings":
    st.title("Settings & Authentication")
    
    st.markdown("<div class='glass-card'>", unsafe_allow_html=True)
    st.subheader("Configure Credentials")
    st.info("Add your Gemini API key from Google AI Studio to enable AI match scoring and outreach generation.")
    
    settings = database.get_settings()
    api_key = st.text_input("Gemini API Key", value=settings.get("gemini_api_key") or "", type="password", placeholder="Paste your Gemini API key")
    mode = st.selectbox("LinkedIn Scraper Mode", ["guest", "session"], index=["guest", "session"].index(settings.get("scrape_mode") or "guest"))
    kw = st.text_input("Default Keywords", value=settings.get("search_keywords") or "")
    loc = st.text_input("Default Location", value=settings.get("search_location") or "")
    
    st.markdown("<hr style='border-color: rgba(255,255,255,0.08); margin: 20px 0;'>", unsafe_allow_html=True)
    st.subheader("Resume Data")
    resume_text = st.text_area("Resume Text", value=settings.get("resume_text") or "", height=250, placeholder="Paste details...")
    
    col1, col2 = st.columns([1, 1])
    with col1:
        if st.button("Save Settings"):
            cleaned_key = (api_key or "").strip()
            os.environ["GEMINI_API_KEY"] = cleaned_key
            database.save_settings(cleaned_key, resume_text, kw, loc, mode)
            try:
                llm_agent.get_gemini_client(cleaned_key)
                st.success("Gemini connection is ready.")
            except Exception as e:
                st.warning(f"Settings saved, but Gemini validation failed: {e}")
            st.rerun()
    with col2:
        if st.button("Test Gemini Connection"):
            cleaned_key = (api_key or "").strip()
            if not cleaned_key:
                st.error("Enter a Gemini API key first.")
            else:
                os.environ["GEMINI_API_KEY"] = cleaned_key
                try:
                    llm_agent.get_gemini_client(cleaned_key)
                    st.success("Gemini API key is valid and connected.")
                except Exception as e:
                    st.error(f"Gemini connection failed: {e}")
        
    st.markdown("</div>", unsafe_allow_html=True)
    
    # Session setup block
    if mode == "session":
        st.markdown("<div class='glass-card'>", unsafe_allow_html=True)
        st.subheader("LinkedIn Authenticator (Session Mode)")
        st.markdown("Launch the Chromium browser configuration to sign in once, storing session state so scraping executes headlessly.")
        
        auth_btn = st.button("Launch Auth Window", disabled=SessionAuthState.is_running)
        if auth_btn:
            thread = threading.Thread(target=run_auth_background)
            thread.daemon = True
            thread.start()
            st.info("Authentication thread launched.")
            time.sleep(0.5)
            st.rerun()
            
        if SessionAuthState.is_running:
            st.info("Browser window open. Please log in to LinkedIn. Watching logs below...")
            st.code("\n".join(SessionAuthState.logs), language="bash")
            time.sleep(2)
            st.rerun()
        else:
            if SessionAuthState.logs:
                st.code("\n".join(SessionAuthState.logs), language="bash")
        
        st.markdown("</div>", unsafe_allow_html=True)
