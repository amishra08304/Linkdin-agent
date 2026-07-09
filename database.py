import sqlite3
import json
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lumina.db")

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Create settings table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS settings (
        id INTEGER PRIMARY KEY CHECK (id = 1),
        gemini_api_key TEXT,
        resume_text TEXT,
        search_keywords TEXT,
        search_location TEXT,
        scrape_mode TEXT DEFAULT 'guest'
    )
    """)
    
    # Create jobs table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS jobs (
        id TEXT PRIMARY KEY,
        title TEXT NOT NULL,
        company TEXT NOT NULL,
        location TEXT,
        link TEXT,
        description TEXT,
        date_scraped DATETIME DEFAULT CURRENT_TIMESTAMP,
        match_score INTEGER,
        match_analysis TEXT,
        cover_letter TEXT,
        outreach_message TEXT,
        status TEXT DEFAULT 'scraped'
    )
    """)
    
    # Insert default settings if not exists
    cursor.execute("INSERT OR IGNORE INTO settings (id, gemini_api_key, resume_text, search_keywords, search_location, scrape_mode) VALUES (1, '', '', '', '', 'guest')")
    
    conn.commit()
    conn.close()

def get_settings():
    conn = get_db_connection()
    row = conn.execute("SELECT * FROM settings WHERE id = 1").fetchone()
    conn.close()
    if row:
        return dict(row)
    return {}

def save_settings(gemini_api_key, resume_text, search_keywords, search_location, scrape_mode):
    conn = get_db_connection()
    conn.execute("""
    UPDATE settings 
    SET gemini_api_key = ?, resume_text = ?, search_keywords = ?, search_location = ?, scrape_mode = ?
    WHERE id = 1
    """, (gemini_api_key, resume_text, search_keywords, search_location, scrape_mode))
    conn.commit()
    conn.close()

def add_jobs(jobs_list):
    conn = get_db_connection()
    added_count = 0
    for job in jobs_list:
        try:
            conn.execute("""
            INSERT INTO jobs (id, title, company, location, link, description, status)
            VALUES (?, ?, ?, ?, ?, ?, 'scraped')
            ON CONFLICT(id) DO UPDATE SET
                title=excluded.title,
                company=excluded.company,
                location=excluded.location,
                link=excluded.link,
                description=coalesce(nullif(excluded.description, ''), description)
            """, (
                job['id'],
                job['title'],
                job['company'],
                job.get('location', ''),
                job.get('link', ''),
                job.get('description', '')
            ))
            added_count += 1
        except Exception as e:
            print(f"Error saving job {job.get('id')}: {e}")
    conn.commit()
    conn.close()
    return added_count

def get_jobs(status_filter=None, min_score=None):
    conn = get_db_connection()
    query = "SELECT * FROM jobs"
    params = []
    conditions = []
    
    if status_filter:
        conditions.append("status = ?")
        params.append(status_filter)
    if min_score is not None:
        conditions.append("match_score >= ?")
        params.append(min_score)
        
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
        
    query += " ORDER BY date_scraped DESC"
    
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_job(job_id):
    conn = get_db_connection()
    row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    conn.close()
    if row:
        return dict(row)
    return None

def update_job_status(job_id, status):
    conn = get_db_connection()
    conn.execute("UPDATE jobs SET status = ? WHERE id = ?", (status, job_id))
    conn.commit()
    conn.close()

def update_job_analysis(job_id, match_score, match_analysis):
    conn = get_db_connection()
    conn.execute("""
    UPDATE jobs 
    SET match_score = ?, match_analysis = ? 
    WHERE id = ?
    """, (match_score, match_analysis, job_id))
    conn.commit()
    conn.close()

def update_job_generations(job_id, cover_letter, outreach_message):
    conn = get_db_connection()
    conn.execute("""
    UPDATE jobs 
    SET cover_letter = ?, outreach_message = ? 
    WHERE id = ?
    """, (cover_letter, outreach_message, job_id))
    conn.commit()
    conn.close()

def delete_job(job_id):
    conn = get_db_connection()
    conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
    conn.commit()
    conn.close()

# Initialize on run
if __name__ == "__main__":
    init_db()
    print("Database initialized.")
