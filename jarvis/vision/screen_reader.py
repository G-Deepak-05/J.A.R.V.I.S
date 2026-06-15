import os
import subprocess
import sys

# Dynamic imports for native Apple Vision OCR
try:
    import objc
    import Cocoa
    import Vision
    from Foundation import NSURL
    HAS_NATIVE_OCR = True
except ImportError:
    HAS_NATIVE_OCR = False

SCREENSHOT_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "vision", "screenshot.png"))

def capture_screen() -> str:
    """
    Captures a screenshot of the display.
    On macOS, runs native 'screencapture -x' (silent mode).
    On other platforms, falls back to PyAutoGUI.
    """
    os.makedirs(os.path.dirname(SCREENSHOT_PATH), exist_ok=True)
    try:
        if sys.platform == "darwin":
            subprocess.run(["screencapture", "-x", SCREENSHOT_PATH], check=True)
        else:
            import pyautogui
            screenshot = pyautogui.screenshot()
            screenshot.save(SCREENSHOT_PATH)
        return SCREENSHOT_PATH
    except Exception as e:
        print(f"[ScreenReader] Failed to take screenshot: {e}")
        return ""

def read_screen_text() -> str:
    """
    Captures the screen and extracts text using Apple's high-fidelity native Vision framework.
    Falls back to pytesseract if on non-Mac platforms.
    """
    img_path = capture_screen()
    if not img_path or not os.path.exists(img_path):
        return "Error: Screen capture was unsuccessful."

    if sys.platform == "darwin" and HAS_NATIVE_OCR:
        try:
            url = NSURL.fileURLWithPath_(img_path)
            
            # Initialize Vision handler with the image URL
            handler = Vision.VNImageRequestHandler.alloc().initWithURL_options_(url, None)
            
            # Create the text recognition request
            request = Vision.VNRecognizeTextRequest.alloc().init()
            request.setRecognitionLevel_(Vision.VNRequestTextRecognitionLevelAccurate)
            
            # Execute request
            success, error = handler.performRequests_error_([request], None)
            if not success:
                return f"OCR Error: {error}"
                
            # Parse extracted text candidates
            results = request.results()
            lines = []
            for item in results:
                candidates = item.topCandidates_(1)
                if candidates:
                    lines.append(candidates[0].string())
                    
            return "\n".join(lines)
        except Exception as e:
            return f"Error using macOS native OCR: {str(e)}"
    else:
        try:
            import pytesseract
            from PIL import Image
            img = Image.open(img_path)
            return pytesseract.image_to_string(img)
        except ImportError:
            return "OCR Engine missing. Native Apple Vision OCR is unavailable (requires macOS & pyobjc). PyTesseract not found."
