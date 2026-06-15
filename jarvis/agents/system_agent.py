import subprocess
import sys
import pyautogui

def execute_system_command(command_str: str) -> str:
    """
    Parses a natural language system command and executes the appropriate automation.
    Examples:
    - "open chrome"
    - "volume up", "mute"
    - "play music", "pause music"
    - "sleep my computer"
    """
    cmd = command_str.lower().strip()
    
    # 1. Open Applications & Websites
    if "open" in cmd or "navigate" in cmd or "go to" in cmd:
        # Extract target
        target = cmd.replace("open", "").replace("navigate to", "").replace("navigate", "").replace("go to", "").strip()
        
        # Check if the target is a known website or ends with .com/.org/.net etc.
        is_website = False
        url = ""
        
        website_mapping = {
            "youtube": "https://youtube.com",
            "google": "https://google.com",
            "github": "https://github.com",
            "stackoverflow": "https://stackoverflow.com",
            "gmail": "https://mail.google.com",
            "reddit": "https://reddit.com"
        }
        
        matched_site = None
        for site_key in website_mapping:
            if site_key in target:
                matched_site = site_key
                break
                
        if matched_site:
            is_website = True
            url = website_mapping[matched_site]
        elif target.endswith(".com") or target.endswith(".org") or target.endswith(".net") or "http" in target:
            is_website = True
            url = target if "http" in target else "https://" + target

        if is_website:
            # Check if user specified a browser
            browser = None
            if "chrome" in target:
                browser = "Google Chrome"
            elif "safari" in target:
                browser = "Safari"
                
            try:
                if sys.platform == "darwin":
                    if browser:
                        subprocess.run(["open", "-a", browser, url], check=True)
                        return f"Opening {url} in {browser}."
                    else:
                        subprocess.run(["open", url], check=True)
                        return f"Opening {url}."
                else:
                    import webbrowser
                    webbrowser.open(url)
                    return f"Opening {url}."
            except Exception as e:
                return f"Error opening website: {str(e)}"
                
        # If not a website, open as local application
        app_name = target
        # Clean conversational suffixes (e.g., "chrome browser" -> "chrome")
        for suffix in ["browser", "app", "application"]:
            if app_name.endswith(suffix):
                app_name = app_name[:-len(suffix)].strip()
                
        # Map common shorthand to official app names on macOS
        app_mapping = {
            "chrome": "Google Chrome",
            "google chrome": "Google Chrome",
            "vs code": "Visual Studio Code",
            "vscode": "Visual Studio Code",
            "code": "Visual Studio Code",
            "safari": "Safari",
            "spotify": "Spotify",
            "terminal": "Terminal",
            "finder": "Finder"
        }
        target_app = app_mapping.get(app_name, app_name.capitalize())
        
        try:
            if sys.platform == "darwin":
                subprocess.run(["open", "-a", target_app], check=True)
                return f"Successfully opened {target_app}."
            else:
                pyautogui.press("win")
                pyautogui.write(target_app)
                pyautogui.press("enter")
                return f"Attempted to open {target_app} via search shortcut."
        except Exception as e:
            return f"Error opening application: {str(e)}"

    # 2. Volume Adjustments
    elif "volume" in cmd or "mute" in cmd or "unmute" in cmd:
        if "up" in cmd or "increase" in cmd:
            if sys.platform == "darwin":
                subprocess.run(["osascript", "-e", "set volume output volume (output volume of (get volume settings) + 10)"])
                return "Increased volume by 10%."
            else:
                pyautogui.press("volumeup")
                return "Increased volume."
        elif "down" in cmd or "decrease" in cmd:
            if sys.platform == "darwin":
                subprocess.run(["osascript", "-e", "set volume output volume (output volume of (get volume settings) - 10)"])
                return "Decreased volume by 10%."
            else:
                pyautogui.press("volumedown")
                return "Decreased volume."
        elif "mute" in cmd:
            if sys.platform == "darwin":
                subprocess.run(["osascript", "-e", "set volume with output muted"])
                return "Toggled mute state."
            else:
                pyautogui.press("volumemute")
                return "Toggled mute."

    # 3. Media Controls
    elif "play" in cmd or "pause" in cmd or "resume" in cmd:
        if sys.platform == "darwin":
            # Direct media toggle via Spotify or generic keystroke
            # Attempt Spotify playpause first, fallback to generic Spacebar press via System Events
            script = 'tell application "Spotify" to playpause'
            res = subprocess.run(["osascript", "-e", script], capture_output=True)
            if res.returncode != 0:
                # Generic Spacebar fallback
                subprocess.run(["osascript", "-e", 'tell application "System Events" to key code 49'])
            return "Toggled music play/pause state."
        else:
            pyautogui.press("playpause")
            return "Sent play/pause keystroke."

    # 4. Power Controls
    elif "sleep" in cmd or "lock" in cmd:
        if sys.platform == "darwin":
            subprocess.run(["osascript", "-e", 'tell application "System Events" to sleep'])
            return "Putting computer to sleep."
        else:
            return "Power actions are platform-restricted. Could not execute."
            
    elif "shutdown" in cmd:
        return "Shutdown requested. For safety, this command is logged but not executed automatically."

    return f"System command '{command_str}' parsed but no matching action was found."
