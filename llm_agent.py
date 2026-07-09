import json
import os
from pydantic import BaseModel, Field
from google import genai
from google.genai import types
import database

# Structured output schema for matchmaking
class MatchResult(BaseModel):
    match_score: int = Field(..., description="A match score between 0 and 100 based on how well the candidate's profile matches the job requirements.")
    pros: list[str] = Field(..., description="Key qualifications, skills, or experiences of the candidate that perfectly match the job requirements.")
    gaps: list[str] = Field(..., description="Qualifications, skills, or experiences required by the job that are missing or weak in the candidate's profile.")
    recommendation: str = Field(..., description="A 2-3 sentence overall recommendation (e.g. 'Strong Match - Recommended to apply', 'Moderate Match - Apply with caution', 'Weak Match - Skip') and key rationale.")

def get_gemini_client(api_key=None):
    """Initialize Gemini Client using setting key or environment variable"""
    if not api_key:
        settings = database.get_settings()
        api_key = settings.get("gemini_api_key") or os.environ.get("GEMINI_API_KEY")
    
    if not api_key:
        raise ValueError("Gemini API Key is not configured. Please add it in Settings.")
        
    return genai.Client(api_key=api_key)

def analyze_job_match(job_id, api_key=None):
    """
    Compare job description with candidate's resume using Gemini.
    Saves the output to the database.
    """
    job = database.get_job(job_id)
    if not job:
        raise ValueError(f"Job with ID {job_id} not found in database.")
        
    settings = database.get_settings()
    resume_text = settings.get("resume_text")
    
    if not resume_text:
        raise ValueError("Resume is not configured. Please add your resume in Settings.")
        
    if not job.get("description"):
        raise ValueError("Job description is empty. Cannot perform analysis.")

    client = get_gemini_client(api_key)
    
    prompt = f"""
    You are an expert technical recruiter. Analyze how well the candidate's resume matches the job description.
    
    CANDIDATE RESUME:
    ---
    {resume_text}
    ---
    
    JOB TITLE: {job.get('title')}
    COMPANY: {job.get('company')}
    JOB DESCRIPTION:
    ---
    {job.get('description')}
    ---
    
    Provide your analysis as a structured JSON object according to the schema provided.
    """
    
    try:
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=MatchResult,
                temperature=0.2,
            ),
        )
        
        # Parse result
        result_json = response.text
        result_data = json.loads(result_json)
        
        # Save to DB
        database.update_job_analysis(
            job_id=job_id,
            match_score=int(result_data["match_score"]),
            match_analysis=result_json
        )
        return result_data
        
    except Exception as e:
        print(f"Error analyzing job match for {job_id}: {e}")
        # Return fallback error structure
        error_result = {
            "match_score": 0,
            "pros": [],
            "gaps": ["Error during AI processing. Please verify your Gemini API key and connection."],
            "recommendation": f"Failed to run analysis: {str(e)}"
        }
        return error_result

def generate_outreach_and_cover_letter(job_id, api_key=None):
    """
    Generate cover letter and LinkedIn outreach messages tailored to the job.
    Saves the output to the database.
    """
    job = database.get_job(job_id)
    if not job:
        raise ValueError(f"Job with ID {job_id} not found.")
        
    settings = database.get_settings()
    resume_text = settings.get("resume_text")
    
    if not resume_text:
        raise ValueError("Resume is not configured. Please add your resume in Settings.")
        
    client = get_gemini_client(api_key)
    
    prompt = f"""
    You are a professional career coach. Write a customized Cover Letter and LinkedIn outreach messages for this candidate.
    
    CANDIDATE RESUME:
    ---
    {resume_text}
    ---
    
    JOB TITLE: {job.get('title')}
    COMPANY: {job.get('company')}
    JOB DESCRIPTION:
    ---
    {job.get('description')}
    ---
    
    Generate two documents:
    1. A tailored, professional Cover Letter (about 250-350 words). Address the hiring manager or company recruiting team. Highlight specific projects or skills in the resume that directly solve problems mentioned in the job description.
    2. A LinkedIn connection request note (under 300 characters including spaces) that is friendly and direct.
    3. A longer LinkedIn InMail outreach message (under 1000 characters) to send to a recruiter or manager at the company.
    
    Respond in JSON format with three fields:
    - cover_letter: The full text of the cover letter.
    - connection_note: The short LinkedIn message (under 300 chars).
    - inmail_message: The InMail outreach message (under 1000 chars).
    """
    
    class OutreachResult(BaseModel):
        cover_letter: str = Field(..., description="Tailored cover letter text.")
        connection_note: str = Field(..., description="Short 300-character LinkedIn request note.")
        inmail_message: str = Field(..., description="Recruiter InMail outreach message under 1000 characters.")
        
    try:
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=OutreachResult,
                temperature=0.7,
            ),
        )
        
        result_data = json.loads(response.text)
        
        # Combine outreach messages into the outreach_message database field (or save JSON)
        outreach_combined = json.dumps({
            "connection_note": result_data["connection_note"],
            "inmail_message": result_data["inmail_message"]
        })
        
        # Save to DB
        database.update_job_generations(
            job_id=job_id,
            cover_letter=result_data["cover_letter"],
            outreach_message=outreach_combined
        )
        
        return result_data
        
    except Exception as e:
        print(f"Error generating outreach for {job_id}: {e}")
        return {
            "cover_letter": f"Failed to generate cover letter: {str(e)}",
            "connection_note": "Failed to generate outreach note.",
            "inmail_message": "Failed to generate InMail message."
        }
