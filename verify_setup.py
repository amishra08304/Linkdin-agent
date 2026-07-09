import sys
import os

def test_imports():
    print("Python version:", sys.version)
    print("Workspace path:", os.getcwd())
    
    try:
        import database
        database.init_db()
        print("[SUCCESS] database module and DB initialization successful.")
    except Exception as e:
        print("[FAIL] database module check failed:", e)
        return False
        
    try:
        import scraper
        print("[SUCCESS] scraper module loaded.")
    except Exception as e:
        print("[FAIL] scraper module check failed:", e)
        return False
        
    try:
        import llm_agent
        print("[SUCCESS] llm_agent module loaded.")
    except Exception as e:
        print("[FAIL] llm_agent module check failed:", e)
        return False
        
    try:
        import fastapi
        import uvicorn
        print("[SUCCESS] FastAPI and Uvicorn loaded.")
    except Exception as e:
        print("[FAIL] FastAPI/Uvicorn check failed:", e)
        return False

    try:
        from playwright.sync_api import sync_playwright
        print("[SUCCESS] Playwright library loaded.")
    except Exception as e:
        print("[FAIL] Playwright check failed:", e)
        return False
        
    print("\nLumina system modules verified successfully.")
    return True

if __name__ == "__main__":
    success = test_imports()
    sys.exit(0 if success else 1)
