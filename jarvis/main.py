import os
import sys
import json
import asyncio
import threading
from typing import Set
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import psutil
import shutil

# Local imports
from core.router import route_intent
from core.memory import add_chat_message, get_chat_history, get_preference, set_preference, add_document_to_rag, search_rag
from models.qwen import query_qwen
from models.deepseek import query_deepseek
from vision.face_auth import verify_face_once, register_face_from_webcam, AUTHORIZED_FACE_PATH
from vision.screen_reader import read_screen_text
from voice.tts import speak
from voice.stt import listen_and_transcribe
from voice.wakeword import WakeWordDetector
from agents.system_agent import execute_system_command
from agents.browser_agent import search_duckduckgo, browse_and_extract

app = FastAPI(title="JARVIS Backend", version="1.0")

# Enable CORS for frontend dashboard
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global states
is_locked = True
active_websockets: Set[WebSocket] = set()
wake_detector = None
voice_processing = False
main_loop = None

async def broadcast_status(msg_type: str, data: dict):
    """Sends JSON updates to all connected websocket clients."""
    payload = {"type": msg_type, **data}
    disconnected = []
    for ws in active_websockets:
        try:
            await ws.send_json(payload)
        except Exception:
            disconnected.append(ws)
            
    for ws in disconnected:
        active_websockets.remove(ws)

def log_event(message: str, category: str = "SYSTEM"):
    """Logs system events to the console and broadcasts to WebSocket logs."""
    print(f"[{category}] {message}")
    global main_loop
    if main_loop and main_loop.is_running():
        asyncio.run_coroutine_threadsafe(
            broadcast_status("log", {"message": message, "category": category}),
            main_loop
        )

# --- Background Task: System Metrics Monitor ---
async def monitor_system_metrics():
    global is_locked
    while True:
        try:
            cpu = psutil.cpu_percent()
            ram = psutil.virtual_memory().percent
            has_profile = os.path.exists(AUTHORIZED_FACE_PATH)
            
            await broadcast_status("stats", {
                "cpu": cpu,
                "ram": ram,
                "locked": is_locked,
                "has_face_profile": has_profile
            })
        except Exception as e:
            print(f"Error checking stats: {e}")
        await asyncio.sleep(1.5)

# --- Intent Action Execution ---
async def process_user_query(query: str, client_id: str = "direct"):
    """
    Core brain coordinator: Routes query, triggers logic, streams LLM outputs,
    performs computer/browser automation, and speaks results.
    """
    global is_locked
    if is_locked:
        # If locked, check face recognition first
        log_event("Jarvis is locked. Running face verification...", "SECURITY")
        verify_res = verify_face_once()
        if verify_res["authorized"]:
            is_locked = False
            log_event(f"Face recognized: {verify_res['name']}. Access Granted.", "SECURITY")
            speak(f"Welcome back. How can I help you today?")
            await broadcast_status("lock_state", {"locked": False})
        else:
            log_event("Face unrecognized. Access Denied.", "SECURITY")
            speak("Access denied. Please show your face to the camera.")
            return

    log_event(f"Received query: '{query}'", "INPUT")
    add_chat_message("user", query)
    
    # 1. Intent routing
    route = route_intent(query)
    category = route["category"]
    reason = route["reason"]
    log_event(f"Routed intent to {category} ({reason})", "BRAIN")
    await broadcast_status("routing", {"category": category, "reason": reason})

    # 2. Executing actions
    if category == "SYSTEM_CONTROL":
        await broadcast_status("chat_chunk", {"role": "jarvis", "content": "Executing system command...", "category": category})
        res = execute_system_command(query)
        log_event(f"System Action Result: {res}", "SYSTEM")
        speak(res)
        add_chat_message("jarvis", res, category)
        await broadcast_status("chat_done", {"content": res, "category": category})
        
    elif category == "BROWSER_CONTROL":
        # Check if the query is a navigation command rather than a search query
        query_lower = query.lower()
        if "open" in query_lower or "navigate" in query_lower or "go to" in query_lower:
            await broadcast_status("chat_chunk", {"role": "jarvis", "content": "Navigating to website...", "category": category})
            res = execute_system_command(query)
            log_event(f"Browser Direct Navigation: {res}", "BROWSER")
            speak(res)
            add_chat_message("jarvis", res, category)
            await broadcast_status("chat_done", {"content": res, "category": category})
            return
            
        await broadcast_status("chat_chunk", {"role": "jarvis", "content": f"Searching the web for '{query}'...", "category": category})
        search_results = search_duckduckgo(query)
        if not search_results:
            reply = "I searched the web but couldn't retrieve any matches."
            speak(reply)
            add_chat_message("jarvis", reply, category)
            await broadcast_status("chat_done", {"content": reply, "category": category})
            return
            
        # Compile summary
        log_event(f"Found {len(search_results)} search results. Summarizing...", "BROWSER")
        summarization_prompt = (
            f"The user wants information: \"{query}\". Here are web search results:\n"
            + "\n".join([f"- Title: {r['title']}\n  Snippet: {r['snippet']}\n  Link: {r['url']}" for r in search_results])
            + "\nProvide a concise summary of these facts. Reference links in Markdown format if relevant."
        )
        
        reply_buffer = ""
        await broadcast_status("chat_start", {"role": "jarvis", "category": category})
        
        # Stream summary using Qwen3
        for chunk in query_qwen([{"role": "user", "content": summarization_prompt}], stream=True):
            reply_buffer += chunk
            await broadcast_status("chat_chunk", {"content": chunk, "role": "jarvis"})
            
        speak(reply_buffer)
        add_chat_message("jarvis", reply_buffer, category)
        await broadcast_status("chat_done", {"content": reply_buffer, "category": category, "sources": search_results})

    elif category == "RAG_QUERY":
        await broadcast_status("chat_chunk", {"role": "jarvis", "content": "Searching knowledge base...", "category": category})
        rag_matches = search_rag(query, limit=3)
        if not rag_matches:
            reply = "I couldn't find any documents in my knowledge base matching your query."
            speak(reply)
            add_chat_message("jarvis", reply, category)
            await broadcast_status("chat_done", {"content": reply, "category": category})
            return
            
        log_event(f"Retrieved {len(rag_matches)} chunks. Synthesizing answer...", "KNOWLEDGE")
        rag_prompt = (
            f"Using the following snippets from the user's documents, answer the question: \"{query}\".\n"
            f"If the information is not present in the snippets, explain that you don't have enough information.\n\n"
            + "\n\n".join([f"Source: {m['filename']}\nContent: {m['content']}" for m in rag_matches])
        )
        
        reply_buffer = ""
        await broadcast_status("chat_start", {"role": "jarvis", "category": category})
        for chunk in query_qwen([{"role": "user", "content": rag_prompt}], stream=True):
            reply_buffer += chunk
            await broadcast_status("chat_chunk", {"content": chunk, "role": "jarvis"})
            
        speak(reply_buffer)
        add_chat_message("jarvis", reply_buffer, category)
        await broadcast_status("chat_done", {"content": reply_buffer, "category": category, "sources": rag_matches})

    elif category == "CODING_REASONING":
        # Route logic queries to DeepSeek-R1
        log_event("Initiating DeepSeek-R1 logic parser...", "BRAIN")
        # Pull conversational memory
        history = get_chat_history(limit=5)
        messages = [{"role": "system", "content": "You are JARVIS's logical reasoning engine. Be clear and code-compliant."}]
        for h in history[:-1]: # exclude the latest user query which we append below
            messages.append({"role": h["role"], "content": h["content"]})
        messages.append({"role": "user", "content": query})
        
        reply_buffer = ""
        await broadcast_status("chat_start", {"role": "jarvis", "category": category})
        for chunk in query_deepseek(messages, stream=True):
            reply_buffer += chunk
            await broadcast_status("chat_chunk", {"content": chunk, "role": "jarvis"})
            
        speak("I have processed your coding request.")
        add_chat_message("jarvis", reply_buffer, category)
        await broadcast_status("chat_done", {"content": reply_buffer, "category": category})

    else: # GENERAL_CHAT
        # General chat on Qwen3
        log_event("Responding with general chat model (Qwen3)...", "BRAIN")
        history = get_chat_history(limit=8)
        messages = [{"role": "system", "content": "You are JARVIS, a helpful local voice-enabled AI companion."}]
        for h in history[:-1]:
            messages.append({"role": h["role"], "content": h["content"]})
        messages.append({"role": "user", "content": query})
        
        reply_buffer = ""
        await broadcast_status("chat_start", {"role": "jarvis", "category": category})
        for chunk in query_qwen(messages, stream=True):
            reply_buffer += chunk
            await broadcast_status("chat_chunk", {"content": chunk, "role": "jarvis"})
            
        speak(reply_buffer)
        add_chat_message("jarvis", reply_buffer, category)
        await broadcast_status("chat_done", {"content": reply_buffer, "category": category})

# --- Wake Word Callback Trigger ---
def on_wake_word_detected():
    global voice_processing, is_locked, main_loop
    if voice_processing:
        return
    voice_processing = True
    
    log_event("Wake word triggered!", "VOICE")
    
    # Broadcast wake up state to UI (to trigger animation)
    if main_loop:
        asyncio.run_coroutine_threadsafe(
            broadcast_status("wake_up", {}),
            main_loop
        )
    
    # Simple alert tone/speech
    if is_locked:
        speak("Jarvis is locked. Show your face.", block=True)
        # Scan face
        verify_res = verify_face_once()
        if verify_res["authorized"]:
            is_locked = False
            speak("Welcome. I'm listening.", block=True)
        else:
            speak("Authorization failed.", block=True)
            voice_processing = False
            return
    else:
        speak("Yes?", block=True)

    # Listen for voice command
    log_event("Listening for voice command...", "STT")
    speech_text = listen_and_transcribe(timeout=4, phrase_time_limit=8)
    
    if speech_text:
        # Run standard query process
        if main_loop:
            asyncio.run_coroutine_threadsafe(
                process_user_query(speech_text, client_id="voice"),
                main_loop
            )
    else:
        speak("I didn't catch that.")
        
    voice_processing = False

# --- REST Endpoints ---
@app.get("/api/status")
async def get_status():
    global is_locked
    return {
        "locked": is_locked,
        "face_auth_configured": os.path.exists(AUTHORIZED_FACE_PATH),
        "voice_processing": voice_processing,
    }

@app.get("/api/chat/history")
async def chat_history():
    return get_chat_history(limit=50)

@app.post("/api/chat")
async def text_chat(payload: dict):
    query = payload.get("query")
    if not query:
        raise HTTPException(status_code=400, detail="Missing query parameter")
    # Execute query asynchronously in the background loop
    asyncio.create_task(process_user_query(query))
    return {"status": "processing"}

@app.post("/api/face/verify")
async def force_face_verify():
    global is_locked
    log_event("Manual face authentication request.", "SECURITY")
    res = verify_face_once()
    if res["authorized"]:
        is_locked = False
        speak("System unlocked.")
    else:
        speak("Unauthorized.")
    return res

@app.post("/api/face/register")
async def register_face():
    log_event("Registering new face profile...", "SECURITY")
    res = register_face_from_webcam()
    return res

@app.post("/api/face/toggle-lock")
async def toggle_lock():
    global is_locked
    is_locked = not is_locked
    log_event(f"System locked state set to: {is_locked}", "SECURITY")
    return {"locked": is_locked}

@app.post("/api/rag/upload")
async def upload_rag_file(file: UploadFile = File(...)):
    # Save file temporarily to extract text
    temp_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "temp"))
    os.makedirs(temp_dir, exist_ok=True)
    temp_path = os.path.join(temp_dir, file.filename)
    
    with open(temp_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
        
    try:
        log_event(f"Processing RAG file '{file.filename}'...", "KNOWLEDGE")
        add_document_to_rag(temp_path, file.filename)
        log_event(f"Successfully indexed '{file.filename}' in local vector store.", "KNOWLEDGE")
        return {"status": "success", "message": f"Successfully indexed '{file.filename}'"}
    except Exception as e:
        log_event(f"Failed to index RAG file: {str(e)}", "KNOWLEDGE")
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)

@app.post("/api/vision/read-screen")
async def read_screen():
    log_event("Triggering screenshot OCR screen read...", "VISION")
    extracted_text = read_screen_text()
    if not extracted_text.strip():
        extracted_text = "No text could be found on the screen."
    return {"text": extracted_text}

# --- WebSocket server ---
@app.websocket("/api/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    active_websockets.add(websocket)
    log_event("Dashboard UI connected via WebSocket.", "SYSTEM")
    try:
        while True:
            # Keep socket alive and read incoming requests if needed
            data = await websocket.receive_text()
            # Handle text payloads if any
    except WebSocketDisconnect:
        active_websockets.remove(websocket)
        log_event("Dashboard UI disconnected.", "SYSTEM")

# --- App Lifecycle Hooks ---
@app.on_event("startup")
async def on_startup():
    global wake_detector, main_loop
    main_loop = asyncio.get_running_loop()
    # 1. Start system metrics monitor
    asyncio.create_task(monitor_system_metrics())
    
    # 2. Start wake word detector in background thread
    wake_detector = WakeWordDetector(callback_func=on_wake_word_detected)
    wake_detector.start()
    log_event("JARVIS Assistant service initialized.", "SYSTEM")

@app.on_event("shutdown")
def on_shutdown():
    global wake_detector
    if wake_detector:
        wake_detector.stop()
    log_event("JARVIS Assistant service shutting down.", "SYSTEM")

# --- Serve Static UI files if built ---
DASHBOARD_DIST = os.path.abspath(os.path.join(os.path.dirname(__file__), "ui", "dashboard", "dist"))
if os.path.exists(DASHBOARD_DIST):
    app.mount("/", StaticFiles(directory=DASHBOARD_DIST, html=True), name="static")

if __name__ == "__main__":
    import uvicorn
    # Start server
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
