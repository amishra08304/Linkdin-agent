import asyncio
import re
import urllib.parse
from playwright.async_api import async_playwright
import database

# Stealth setup / headers
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

async def get_job_description_guest(playwright_context, job_id):
    """Fetch job description using public guest API endpoint"""
    page = await playwright_context.new_page()
    url = f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}"
    print(f"Fetching description for job {job_id} from {url}...")
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=15000)
        
        # Check description selectors
        desc_element = await page.query_selector(".show-more-less-html__markup")
        if not desc_element:
            desc_element = await page.query_selector(".description__text")
            
        if desc_element:
            html_content = await desc_element.inner_html()
            # Clean description text roughly (keep some basic HTML tags or convert to markdown)
            text_content = await desc_element.inner_text()
            await page.close()
            return text_content.strip()
        else:
            print(f"Description element not found for job {job_id}")
            # Try to get raw body as backup
            body_text = await page.inner_text("body")
            await page.close()
            if "job description" in body_text.lower() or len(body_text) > 200:
                return body_text.strip()
            return ""
    except Exception as e:
        print(f"Error fetching description for job {job_id}: {e}")
        await page.close()
        return ""

async def scrape_jobs_guest(keywords, location, limit=10):
    """Public LinkedIn Guest Scraper"""
    print(f"Starting guest scrape for Keywords: '{keywords}', Location: '{location}'")
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            user_agent=USER_AGENT,
            viewport={"width": 1280, "height": 800}
        )
        
        jobs = []
        start = 0
        
        while len(jobs) < limit:
            encoded_keywords = urllib.parse.quote(keywords)
            encoded_location = urllib.parse.quote(location)
            # Fetch seeMoreJobPostings page
            url = f"https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?keywords={encoded_keywords}&location={encoded_location}&start={start}"
            
            page = await context.new_page()
            print(f"Crawling list page: {url}")
            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=20000)
                
                # Check for rate limit / auth page redirect
                current_url = page.url
                if "signup" in current_url or "login" in current_url:
                    print("Guest scrape got redirected to login page. Scraping halted.")
                    await page.close()
                    break
                
                # Parse job cards
                # Selector matches cards in seeMoreJobPostings HTML
                cards = await page.query_selector_all("li")
                if not cards or len(cards) == 0:
                    print("No job cards found. Ending search.")
                    await page.close()
                    break
                
                print(f"Found {len(cards)} job cards on page (start={start})")
                
                for card in cards:
                    if len(jobs) >= limit:
                        break
                        
                    # Extract job ID
                    entity_urn = await card.get_attribute("data-entity-urn")
                    job_id = None
                    if entity_urn:
                        # e.g., urn:li:jobPosting:3928172938
                        match = re.search(r"jobPosting:(\d+)", entity_urn)
                        if match:
                            job_id = match.group(1)
                            
                    # Extract Title & Link
                    title_elem = await card.query_selector(".base-search-card__title")
                    link_elem = await card.query_selector(".base-card__full-link")
                    
                    title = ""
                    link = ""
                    if title_elem:
                        title = (await title_elem.inner_text()).strip()
                    if link_elem:
                        link = await link_elem.get_attribute("href")
                        # Clean link
                        link = link.split("?")[0] if link else ""
                        if not job_id and link:
                            # Try to extract from link: /view/some-title-12345678/
                            match = re.search(r"-(\d+)$", link)
                            if match:
                                job_id = match.group(1)
                                
                    if not job_id:
                        continue
                        
                    # Extract Company
                    company_elem = await card.query_selector(".base-search-card__subtitle")
                    company = ""
                    if company_elem:
                        company = (await company_elem.inner_text()).strip()
                        
                    # Extract Location
                    location_elem = await card.query_selector(".job-search-card__location")
                    loc = ""
                    if location_elem:
                        loc = (await location_elem.inner_text()).strip()
                        
                    # Check if job already exists in our db to avoid refetching details
                    existing_job = database.get_job(job_id)
                    description = ""
                    if existing_job and existing_job.get("description"):
                        description = existing_job["description"]
                        print(f"Job {job_id} already exists in DB. Skipping description fetch.")
                    
                    jobs.append({
                        "id": job_id,
                        "title": title or "Unknown Title",
                        "company": company or "Unknown Company",
                        "location": loc,
                        "link": link,
                        "description": description
                    })
                    
                await page.close()
                start += 25
                # Small wait between pages
                await asyncio.sleep(2)
                
            except Exception as e:
                print(f"Error reading guest search page: {e}")
                await page.close()
                break
                
        # Now fetch descriptions for jobs that don't have them
        for job in jobs:
            if not job["description"]:
                # Fetch description
                desc = await get_job_description_guest(context, job["id"])
                job["description"] = desc
                # Throttle requests
                await asyncio.sleep(1.5)
                
        await browser.close()
        
        # Save to DB
        valid_jobs = [j for j in jobs if j["description"]]
        print(f"Scraped {len(valid_jobs)} jobs with full descriptions.")
        added = database.add_jobs(valid_jobs)
        print(f"Saved {added} new/updated jobs to the database.")
        return valid_jobs

async def run_logged_in_session(session_dir="linkedin_session"):
    """
    Launch browser to let the user log in manually.
    Saves cookies and storage state to persistent context.
    In hosted/headless environments, this falls back to non-interactive mode.
    """
    async with async_playwright() as p:
        is_headless = os.environ.get("STREAMLIT_SERVER_HEADLESS", "").lower() == "true" or os.environ.get("CI") == "true"
        browser = await p.chromium.launch_persistent_context(
            session_dir,
            headless=is_headless,
            user_agent=USER_AGENT,
            viewport={"width": 1280, "height": 800}
        )
        page = await browser.new_page()
        await page.goto("https://www.linkedin.com/login")
        if is_headless:
            print("Browser launched in headless mode for server deployment. Interactive login is not available here.")
            print("Use guest scraping mode or run this app locally for full browser-based authentication.")
            await asyncio.sleep(5)
        else:
            print("Browser launched in headful mode. Please log in to LinkedIn.")
            print("Wait for page load. Close the browser window once logged in successfully.")
            
            # Wait until browser context is closed by the user or they reach feed
            while not browser.is_closed():
                try:
                    # Check if logged in (feed is loaded)
                    if "feed" in page.url or "dashboard" in page.url:
                        print("Successfully detected feed page! You are logged in.")
                        # Keep browser open for a few seconds to let cookies sync
                        await asyncio.sleep(5)
                        break
                    await asyncio.sleep(1)
                except Exception:
                    break
                
        await browser.close()
        print("Session saved.")

async def scrape_jobs_session(keywords, location, limit=10, session_dir="linkedin_session"):
    """
    Scrape jobs while logged in using the saved persistent context.
    """
    print(f"Starting session scrape for Keywords: '{keywords}', Location: '{location}'")
    async with async_playwright() as p:
        try:
            # Load persistent context
            browser = await p.chromium.launch_persistent_context(
                session_dir,
                headless=True,
                user_agent=USER_AGENT,
                viewport={"width": 1280, "height": 800}
            )
            
            page = await browser.new_page()
            
            # Go to search
            encoded_keywords = urllib.parse.quote(keywords)
            encoded_location = urllib.parse.quote(location)
            url = f"https://www.linkedin.com/jobs/search/?keywords={encoded_keywords}&location={encoded_location}"
            print(f"Navigating to: {url}")
            
            await page.goto(url, wait_until="load", timeout=30000)
            
            # Wait for job listings container
            try:
                await page.wait_for_selector(".scaffold-layout__list-item, .jobs-search-results__list-item", timeout=10000)
            except Exception:
                # If we get redirected or not logged in
                if "login" in page.url:
                    print("Saved session expired or invalid. Please re-authenticate via settings.")
                    await browser.close()
                    return []
                print("Could not find job listings scaffold. Scraping page details as-is.")
            
            jobs = []
            
            # Scroll results pane to load more items
            try:
                results_pane = await page.query_selector(".jobs-search-results-list")
                if results_pane:
                    for _ in range(3):
                        await results_pane.evaluate("el => el.scrollTop = el.scrollHeight")
                        await asyncio.sleep(1)
            except Exception:
                pass
                
            # Get job card items
            cards = await page.query_selector_all(".scaffold-layout__list-item, .jobs-search-results__list-item")
            print(f"Found {len(cards)} job cards on logged-in search page.")
            
            for card in cards[:limit]:
                try:
                    # Get job ID from card (usually has data-occludable-job-id attribute)
                    job_id = await card.get_attribute("data-occludable-job-id")
                    if not job_id:
                        # Fallback: find any link with /jobs/view/
                        link_elem = await card.query_selector("a.job-card-container__link, a.job-card-list__title")
                        if link_elem:
                            href = await link_elem.get_attribute("href")
                            match = re.search(r"/view/(\d+)", href)
                            if match:
                                job_id = match.group(1)
                                
                    if not job_id:
                        continue
                        
                    # Extract title, company, location
                    title_elem = await card.query_selector(".job-card-list__title, .job-card-container__link")
                    company_elem = await card.query_selector(".job-card-container__company-name, .job-card-container__primary-description")
                    location_elem = await card.query_selector(".job-card-container__metadata-item")
                    
                    title = (await title_elem.inner_text()).strip() if title_elem else "Unknown Title"
                    company = (await company_elem.inner_text()).strip() if company_elem else "Unknown Company"
                    # Clean company text (sometimes has ratings or carriage returns)
                    company = company.split("\n")[0].strip()
                    loc = (await location_elem.inner_text()).strip() if location_elem else ""
                    
                    # Link
                    link = f"https://www.linkedin.com/jobs/view/{job_id}/"
                    
                    # Check if we need description
                    existing = database.get_job(job_id)
                    description = ""
                    if existing and existing.get("description"):
                        description = existing["description"]
                    else:
                        # Click on the card to load description on the right panel
                        await card.click()
                        await asyncio.sleep(2) # Wait for panel to load
                        
                        # Find job description panel
                        desc_panel = await page.query_selector(".jobs-description__content, .jobs-box__html-content")
                        if desc_panel:
                            description = (await desc_panel.inner_text()).strip()
                            
                    jobs.append({
                        "id": job_id,
                        "title": title,
                        "company": company,
                        "location": loc,
                        "link": link,
                        "description": description
                    })
                except Exception as card_error:
                    print(f"Error parsing job card: {card_error}")
                    continue
                    
            await browser.close()
            
            # Save to DB
            valid_jobs = [j for j in jobs if j["description"]]
            print(f"Scraped {len(valid_jobs)} jobs from session.")
            added = database.add_jobs(valid_jobs)
            print(f"Saved {added} new/updated jobs to database.")
            return valid_jobs
            
        except Exception as e:
            print(f"Error running session scraper: {e}")
            return []

if __name__ == "__main__":
    # Test script guest mode
    async def main():
        database.init_db()
        jobs = await scrape_jobs_guest("Python Remote", "United States", limit=2)
        print(f"Scraped {len(jobs)} jobs.")
    asyncio.run(main())
