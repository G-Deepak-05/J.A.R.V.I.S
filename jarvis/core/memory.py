import sqlite3
import os
import json
import numpy as np
import requests
import pypdf

DB_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "memory", "db"))
os.makedirs(DB_DIR, exist_ok=True)
DB_PATH = os.path.join(DB_DIR, "memory.db")

OLLAMA_EMBED_URL = "http://127.0.0.1:11434/api/embeddings"
EMBEDDING_MODEL = "qwen3:8b"

def init_db():
    """Initializes sqlite database tables."""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # 1. Preferences
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS preferences (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    ''')
    
    # 2. Chat history
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS chat_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            category TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    
    # 3. RAG document chunks
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS rag_chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            filename TEXT NOT NULL,
            chunk_index INTEGER NOT NULL,
            content TEXT NOT NULL,
            embedding_json TEXT NOT NULL
        )
    ''')
    
    conn.commit()
    conn.close()

# --- Preference Helpers ---
def get_preference(key: str, default=None) -> str:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT value FROM preferences WHERE key = ?", (key,))
    row = cursor.fetchone()
    conn.close()
    return row[0] if row else default

def set_preference(key: str, value: str):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("INSERT OR REPLACE INTO preferences (key, value) VALUES (?, ?)", (key, value))
    conn.commit()
    conn.close()

# --- Chat History Helpers ---
def add_chat_message(role: str, content: str, category: str = None):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO chat_history (role, content, category) VALUES (?, ?, ?)",
        (role, content, category)
    )
    conn.commit()
    conn.close()

def get_chat_history(limit: int = 50) -> list:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT role, content, category, timestamp FROM chat_history ORDER BY id DESC LIMIT ?",
        (limit,)
    )
    rows = cursor.fetchall()
    conn.close()
    
    # Return chronologically (oldest first)
    messages = []
    for r in reversed(rows):
        messages.append({
            "role": r[0],
            "content": r[1],
            "category": r[2],
            "timestamp": r[3]
        })
    return messages

def clear_chat_history():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM chat_history")
    conn.commit()
    conn.close()

def get_embedding(text: str) -> list:
    """
    Fetches text embeddings from local Ollama instance.
    Falls back to a local bag-of-words hash vector if Ollama is busy, offline, or returns an error.
    """
    try:
        response = requests.post(
            OLLAMA_EMBED_URL,
            json={"model": EMBEDDING_MODEL, "prompt": text},
            timeout=10
        )
        if response.status_code == 200:
            return response.json()["embedding"]
        else:
            print(f"[Memory] Ollama embedding API returned status {response.status_code}. Using local fallback.")
    except Exception as e:
        print(f"[Memory] Ollama embedding call failed: {e}. Using local fallback.")
        
    # Local Bag-of-Words Fallback (1024-dimensional space)
    # Allows keyword-based cosine similarity mapping when Ollama is offline or overloaded
    vector = [0.0] * 1024
    # Clean and split words
    words = [w.strip(".,!?\"'()[]{}*-_") for w in text.lower().split() if len(w) > 2]
    for w in words:
        # Deterministic hash index
        idx = abs(hash(w)) % 1024
        vector[idx] += 1.0
    return vector

def add_document_to_rag(file_path: str, filename: str):
    """Reads PDF or txt file, chunks it, fetches embeddings, and stores in SQLite."""
    text = ""
    if filename.endswith(".pdf"):
        try:
            reader = pypdf.PdfReader(file_path)
            for page in reader.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
        except Exception as e:
            raise Exception(f"Failed to read PDF file: {e}")
    else:
        # Standard text file
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                text = f.read()
        except Exception as e:
            raise Exception(f"Failed to read text file: {e}")
            
    if not text.strip():
        raise Exception("Document is empty or contains no readable text.")
        
    # Chunk text (600 characters, 120 character overlap)
    chunks = []
    chunk_size = 600
    overlap = 120
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        start += chunk_size - overlap
        
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Store chunks and their embeddings
    for idx, chunk in enumerate(chunks):
        if not chunk.strip():
            continue
        emb = get_embedding(chunk)
        if emb:
            cursor.execute(
                "INSERT INTO rag_chunks (filename, chunk_index, content, embedding_json) VALUES (?, ?, ?, ?)",
                (filename, idx, chunk, json.dumps(emb))
            )
            
    conn.commit()
    conn.close()

def search_rag(query: str, limit: int = 4) -> list:
    """Vector search: compares query embedding with stored chunk embeddings using numpy cosine similarity."""
    query_emb = get_embedding(query)
    if not query_emb:
        return []
        
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT filename, content, embedding_json FROM rag_chunks")
    rows = cursor.fetchall()
    conn.close()
    
    if not rows:
        return []
        
    results = []
    q_vec = np.array(query_emb)
    q_norm = np.linalg.norm(q_vec)
    
    if q_norm == 0:
        return []
        
    for filename, content, emb_json in rows:
        emb_list = json.loads(emb_json)
        c_vec = np.array(emb_list)
        c_norm = np.linalg.norm(c_vec)
        
        if c_norm == 0:
            continue
            
        similarity = np.dot(q_vec, c_vec) / (q_norm * c_norm)
        results.append({
            "filename": filename,
            "content": content,
            "similarity": float(similarity)
        })
        
    # Sort by similarity descending
    results.sort(key=lambda x: x["similarity"], reverse=True)
    return results[:limit]

# Initialize DB tables on import
init_db()
