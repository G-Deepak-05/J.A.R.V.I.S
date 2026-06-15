import json
from models.qwen import query_qwen

# Keyword-based pre-routing to save LLM inference latency for obvious commands
SYSTEM_KEYWORDS = [
    "open chrome", "open vs code", "open application", "open app",
    "shutdown", "restart", "sleep my mac", "lock pc", "sleep pc",
    "increase volume", "decrease volume", "volume up", "volume down",
    "mute", "unmute", "pause music", "resume music", "play music"
]

BROWSER_KEYWORDS = [
    "search python", "search tutorials", "google for", "search web",
    "search the web", "open youtube", "open website", "navigate to"
]

RAG_KEYWORDS = [
    "summarize my pdf", "summarize document", "in the pdf", "about my note",
    "what does the document say", "from my uploaded file"
]

def route_intent(user_query: str) -> dict:
    """
    Analyzes the query and routes it to the correct handler:
    Returns dict: {"category": "...", "reason": "..."}
    Categories: CODING_REASONING, SYSTEM_CONTROL, BROWSER_CONTROL, RAG_QUERY, GENERAL_CHAT
    """
    query_lower = user_query.lower().strip()
    
    # 1. Quick Keyword Checks
    for kw in SYSTEM_KEYWORDS:
        if kw in query_lower:
            return {"category": "SYSTEM_CONTROL", "reason": f"Matched system keyword '{kw}'"}
            
    for kw in BROWSER_KEYWORDS:
        if kw in query_lower:
            return {"category": "BROWSER_CONTROL", "reason": f"Matched browser keyword '{kw}'"}
            
    for kw in RAG_KEYWORDS:
        if kw in query_lower:
            return {"category": "RAG_QUERY", "reason": f"Matched RAG/document keyword '{kw}'"}

    # 2. LLM-Based Routing for ambiguous queries
    system_prompt = (
        "You are the routing engine of JARVIS, a private AI operating system. "
        "Classify the user's input into exactly one of these categories:\n"
        "1. CODING_REASONING: Code writing, debugging, math, logic, complex analysis.\n"
        "2. SYSTEM_CONTROL: OS controls (open apps, shutdown, volume, media control).\n"
        "3. BROWSER_CONTROL: Web searching, opening websites, browser automation.\n"
        "4. RAG_QUERY: Asking about content from uploaded documents, PDFs, or notes.\n"
        "5. GENERAL_CHAT: Normal chat, greetings, writing helper, general facts.\n\n"
        "Respond ONLY with a JSON object. No explanation outside the JSON. Format:\n"
        "{\n"
        "  \"category\": \"CODING_REASONING\" | \"SYSTEM_CONTROL\" | \"BROWSER_CONTROL\" | \"RAG_QUERY\" | \"GENERAL_CHAT\",\n"
        "  \"reason\": \"Brief explanation of why this category was chosen.\"\n"
        "}"
    )
    
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": f"User query: \"{user_query}\""}
    ]
    
    try:
        response_text = query_qwen(messages)
        # Clean up any potential markdown formatting in response
        cleaned_text = response_text.replace("```json", "").replace("```", "").strip()
        result = json.loads(cleaned_text)
        if "category" in result:
            return result
    except Exception as e:
        # Fallback in case of parsing errors
        pass
        
    # Default fallback
    return {"category": "GENERAL_CHAT", "reason": "Default fallback after routing failure"}
