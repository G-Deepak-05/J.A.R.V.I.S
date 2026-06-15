import requests
import json

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"

def _query_qwen_stream(messages: list):
    payload = {
        "model": "qwen3:8b",
        "messages": messages,
        "stream": True
    }
    try:
        response = requests.post(OLLAMA_URL, json=payload, stream=True, timeout=60)
        response.raise_for_status()
        for line in response.iter_lines():
            if line:
                chunk = json.loads(line.decode('utf-8'))
                if "message" in chunk and "content" in chunk["message"]:
                    yield chunk["message"]["content"]
    except Exception as e:
        yield f"Error calling Qwen3: {str(e)}"

def _query_qwen_sync(messages: list) -> str:
    payload = {
        "model": "qwen3:8b",
        "messages": messages,
        "stream": False
    }
    try:
        response = requests.post(OLLAMA_URL, json=payload, timeout=60)
        response.raise_for_status()
        return response.json()["message"]["content"]
    except Exception as e:
        return f"Error calling Qwen3: {str(e)}"

def query_qwen(messages: list, stream: bool = False):
    """
    Sends a chat request to local Qwen3:8b.
    Returns generator if stream=True, returns string if stream=False.
    """
    if stream:
        return _query_qwen_stream(messages)
    else:
        return _query_qwen_sync(messages)
