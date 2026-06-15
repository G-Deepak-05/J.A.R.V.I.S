import threading
import time
import speech_recognition as sr

class WakeWordDetector:
    def __init__(self, callback_func):
        self.callback = callback_func
        self.running = False
        self.thread = None

    def start(self):
        """Starts the background wake word listener thread."""
        if self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self._listen_loop, name="WakeWordThread")
        self.thread.daemon = True
        self.thread.start()
        print("[WakeWord] Detector started in background.")

    def stop(self):
        """Stops the listener thread."""
        self.running = False
        if self.thread:
            self.thread.join(timeout=2)
        print("[WakeWord] Detector stopped.")

    def _listen_loop(self):
        r = sr.Recognizer()
        r.dynamic_energy_threshold = True
        r.pause_threshold = 0.5  # Keep wake-word listen window snappy
        
        mic_working = True
        
        while self.running:
            try:
                with sr.Microphone() as source:
                    if not mic_working:
                        print("[WakeWord] Microphone successfully accessed. Resuming listener.")
                        mic_working = True
                        
                    # Snappy noise calibration
                    r.adjust_for_ambient_noise(source, duration=0.2)
                    print("[WakeWord] Listening...")
                    # 3-second timeout and 3-second phrase limit to capture "Hey Jarvis" cleanly
                    audio = r.listen(source, timeout=3.0, phrase_time_limit=3.0)
                
                # Transcribe the audio snippet
                text = r.recognize_google(audio).lower().strip()
                
                if "jarvis" in text or "hey jarvis" in text:
                    print(f"[WakeWord] Wake word detected: '{text}'!")
                    self.callback()
                    time.sleep(2.0)
                    
            except (sr.WaitTimeoutError, sr.UnknownValueError):
                # Normal silent/unrecognized loops, just continue
                continue
            except Exception as e:
                err_str = str(e)
                # Suppress PortAudio / PyAudio initialization tracebacks
                if "NoneType" in err_str or "device" in err_str or "unspecified" in err_str.lower() or "audio" in err_str.lower():
                    if mic_working:
                        print("\n[WakeWord] WARNING: Unable to access the default microphone device.")
                        print("[WakeWord] Please check if your terminal app (Terminal, iTerm, or VS Code) has 'Microphone' permission enabled in:")
                        print("           System Settings -> Privacy & Security -> Microphone")
                        print("[WakeWord] Retrying in 5 seconds...\n")
                        mic_working = False
                    time.sleep(5.0)
                else:
                    print(f"[WakeWord] Error in listener loop: {e}")
                    time.sleep(1.0)

