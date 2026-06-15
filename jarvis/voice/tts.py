import subprocess
import sys
import threading

def speak(text: str, block: bool = False):
    """
    Speaks the provided text.
    On macOS, uses the built-in natural-sounding 'say' utility.
    On other platforms, falls back to logging or pyttsx3.
    """
    def run_speak():
        # Clean text of code blocks or weird chars before reading
        clean_text = text.replace("`", "").replace("*", "").replace("#", "")
        # Limit speech to avoid infinite output loops
        if len(clean_text) > 500:
            clean_text = clean_text[:500] + "... and so on."
            
        print(f"[TTS] Jarvis: {clean_text}")
        
        if sys.platform == "darwin":
            # Use macOS built-in TTS
            # Samantha is the default natural female voice, but we can also let macOS choose default
            subprocess.run(["say", "-v", "Samantha", clean_text])
        else:
            try:
                import pyttsx3
                engine = pyttsx3.init()
                engine.say(clean_text)
                engine.runAndWait()
            except Exception:
                # Fallback to console print if no TTS engine is available
                pass

    if block:
        run_speak()
    else:
        t = threading.Thread(target=run_speak)
        t.daemon = True
        t.start()
