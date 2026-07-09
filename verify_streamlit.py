import sys
import py_compile

def test_streamlit_setup():
    try:
        import streamlit as st
        print("[SUCCESS] Streamlit library loaded.")
    except Exception as e:
        print("[FAIL] Streamlit check failed:", e)
        return False
        
    try:
        # Check app.py syntax
        py_compile.compile("app.py", doraise=True)
        print("[SUCCESS] app.py compiles without syntax errors.")
    except Exception as e:
        print("[FAIL] app.py syntax check failed:", e)
        return False
        
    print("\nLumina Streamlit system modules verified successfully.")
    return True

if __name__ == "__main__":
    success = test_streamlit_setup()
    sys.exit(0 if success else 1)
