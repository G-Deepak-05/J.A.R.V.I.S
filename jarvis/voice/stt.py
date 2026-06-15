import speech_recognition as sr

def listen_and_transcribe(timeout: int = 5, phrase_time_limit: int = 10) -> str:
    """
    Listens to the microphone and transcribes speech to text.
    Stops listening automatically when the user stops speaking.
    """
    r = sr.Recognizer()
    
    # Configure thresholds for speech detection
    r.dynamic_energy_threshold = True
    r.pause_threshold = 0.8
    
    try:
        with sr.Microphone() as source:
            print("[STT] Adjusting for ambient noise...")
            r.adjust_for_ambient_noise(source, duration=0.5)
            print("[STT] Listening...")
            audio = r.listen(source, timeout=timeout, phrase_time_limit=phrase_time_limit)
    except (sr.WaitTimeoutError, OSError) as e:
        # Portaudio or timeout issues
        print(f"[STT] Listen timeout or audio device unavailable: {e}")
        return ""
        
    try:
        # We use standard google recognizer for high accuracy, low latency, and zero dependency build issues.
        # Can easily be swapped with Whisper offline using `whisper` library if installed.
        text = r.recognize_google(audio)
        print(f"[STT] User said: {text}")
        return text
    except sr.UnknownValueError:
        print("[STT] Could not understand audio.")
        return ""
    except sr.RequestError as e:
        print(f"[STT] Speech recognition API request error: {e}")
        return ""
