import React, { useState, useEffect, useRef } from 'react';

interface ChatMessage {
  role: 'user' | 'jarvis';
  content: string;
  category?: string;
  timestamp?: string;
  sources?: any[];
}

interface ActivityLog {
  message: string;
  category: string;
  time: string;
}

export default function App() {
  // Connection states
  const [wsConnected, setWsConnected] = useState(false);
  
  // System states
  const [cpu, setCpu] = useState(0);
  const [ram, setRam] = useState(0);
  const [locked, setLocked] = useState(true);
  const [hasFaceProfile, setHasFaceProfile] = useState(false);
  
  // Chat / STT / Processing states
  const [history, setHistory] = useState<ChatMessage[]>([]);
  const [inputText, setInputText] = useState('');
  const [isProcessing, setIsProcessing] = useState(false);
  const [micActive, setMicActive] = useState(false);
  const [routingInfo, setRoutingInfo] = useState<{ category: string; reason: string } | null>(null);
  const [streamingReply, setStreamingReply] = useState<string>('');
  
  // Files / RAG list
  const [uploadedFiles, setUploadedFiles] = useState<{ name: string; size: string }[]>([]);
  const [uploading, setUploading] = useState(false);
  
  // Logs
  const [logs, setLogs] = useState<ActivityLog[]>([]);
  
  // Refs
  const chatEndRef = useRef<HTMLDivElement>(null);
  const logsEndRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const wsRef = useRef<WebSocket | null>(null);

  const API_BASE = 'http://localhost:8000';
  const WS_URL = 'ws://localhost:8000/api/ws';

  // Fetch initial history, status, preferences
  useEffect(() => {
    fetchStatus();
    fetchHistory();
    connectWebSocket();

    return () => {
      if (wsRef.current) wsRef.current.close();
    };
  }, []);

  // Auto-scroll chat and logs
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [history, streamingReply]);

  useEffect(() => {
    logsEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [logs]);

  const fetchStatus = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/status`);
      const data = await res.json();
      setLocked(data.locked);
      setHasFaceProfile(data.face_auth_configured);
      setMicActive(data.voice_processing);
    } catch (e) {
      console.error('Failed to fetch status:', e);
    }
  };

  const fetchHistory = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/chat/history`);
      const data = await res.json();
      setHistory(data);
    } catch (e) {
      console.error('Failed to fetch history:', e);
    }
  };

  const connectWebSocket = () => {
    const ws = new WebSocket(WS_URL);
    wsRef.current = ws;

    ws.onopen = () => {
      setWsConnected(true);
      addLocalLog('WebSocket connection established.', 'SYSTEM');
    };

    ws.onclose = () => {
      setWsConnected(false);
      addLocalLog('WebSocket disconnected. Attempting reconnect...', 'SYSTEM');
      setTimeout(connectWebSocket, 3000);
    };

    ws.onerror = () => {
      setWsConnected(false);
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        handleSocketMessage(data);
      } catch (e) {
        console.error('Failed to parse WebSocket message:', e);
      }
    };
  };

  const handleSocketMessage = (data: any) => {
    switch (data.type) {
      case 'stats':
        setCpu(data.cpu);
        setRam(data.ram);
        setLocked(data.locked);
        setHasFaceProfile(data.has_face_profile);
        break;
      case 'lock_state':
        setLocked(data.locked);
        break;
      case 'log':
        addLocalLog(data.message, data.category);
        break;
      case 'wake_up':
        setMicActive(true);
        addLocalLog('Wake word triggered! Listening for microphone command...', 'VOICE');
        break;
      case 'routing':
        setRoutingInfo({ category: data.category, reason: data.reason });
        break;
      case 'chat_start':
        setIsProcessing(true);
        setStreamingReply('');
        setRoutingInfo(prev => prev ? { ...prev, category: data.category || prev.category } : null);
        break;
      case 'chat_chunk':
        setIsProcessing(true);
        setStreamingReply(prev => prev + data.content);
        break;
      case 'chat_done':
        setIsProcessing(false);
        setStreamingReply('');
        setRoutingInfo(null);
        setMicActive(false);
        // Refresh full chat logs
        fetchHistory();
        break;
      default:
        break;
    }
  };

  const addLocalLog = (message: string, category: string) => {
    const time = new Date().toLocaleTimeString();
    setLogs(prev => [...prev.slice(-99), { message, category, time }]); // Keep last 100 logs
  };

  // UI Handlers
  const handleSendMessage = async () => {
    if (!inputText.trim()) return;
    const text = inputText;
    setInputText('');
    
    // Optimistic user bubble
    const userMsg: ChatMessage = { role: 'user', content: text, timestamp: new Date().toISOString() };
    setHistory(prev => [...prev, userMsg]);
    setIsProcessing(true);

    try {
      await fetch(`${API_BASE}/api/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: text })
      });
    } catch (e) {
      console.error(e);
      addLocalLog('Failed to transmit message.', 'SYSTEM');
      setIsProcessing(false);
    }
  };

  const triggerFaceVerify = async () => {
    addLocalLog('Initiating face verification...', 'SECURITY');
    try {
      const res = await fetch(`${API_BASE}/api/face/verify`, { method: 'POST' });
      const data = await res.json();
      if (data.authorized) {
        setLocked(false);
        addLocalLog(`Manual verification succeeded: ${data.name}`, 'SECURITY');
      } else {
        addLocalLog(`Verification failed: ${data.message}`, 'SECURITY');
      }
    } catch (e) {
      console.error(e);
      addLocalLog('Failed to trigger face verification.', 'SYSTEM');
    }
  };

  const triggerFaceRegister = async () => {
    addLocalLog('Starting camera face registration...', 'SECURITY');
    try {
      const res = await fetch(`${API_BASE}/api/face/register`, { method: 'POST' });
      const data = await res.json();
      if (data.success) {
        setHasFaceProfile(true);
        addLocalLog('New face profile registered.', 'SECURITY');
        alert('Face profile registered successfully!');
      } else {
        addLocalLog(`Registration failed: ${data.error}`, 'SECURITY');
        alert(`Face profile registration failed: ${data.error}`);
      }
    } catch (e) {
      console.error(e);
      addLocalLog('Error during face registration API request.', 'SYSTEM');
    }
  };

  const toggleLockState = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/face/toggle-lock`, { method: 'POST' });
      const data = await res.json();
      setLocked(data.locked);
      addLocalLog(`System lock state toggled: ${data.locked ? 'LOCKED' : 'UNLOCKED'}`, 'SECURITY');
    } catch (e) {
      console.error(e);
    }
  };

  const triggerScreenRead = async () => {
    addLocalLog('Triggering screenshot OCR read...', 'VISION');
    try {
      const res = await fetch(`${API_BASE}/api/vision/read-screen`, { method: 'POST' });
      const data = await res.json();
      addLocalLog('OCR reading completed.', 'VISION');
      
      // Load OCR result as a prompt for Jarvis
      setInputText(`Here is the text read from my screen: "${data.text.slice(0, 1000)}". Summarize what is happening or guide me on what to do next.`);
    } catch (e) {
      console.error(e);
      addLocalLog('Failed to read screen OCR.', 'SYSTEM');
    }
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;
    const file = files[0];
    
    const sizeStr = `${(file.size / 1024 / 1024).toFixed(2)} MB`;
    setUploading(true);
    addLocalLog(`Uploading document '${file.name}' to knowledge base...`, 'KNOWLEDGE');

    const formData = new FormData();
    formData.append('file', file);

    try {
      const res = await fetch(`${API_BASE}/api/rag/upload`, {
        method: 'POST',
        body: formData
      });
      if (res.ok) {
        addLocalLog(`Successfully indexed '${file.name}'.`, 'KNOWLEDGE');
        setUploadedFiles(prev => [...prev, { name: file.name, size: sizeStr }]);
      } else {
        const data = await res.json();
        addLocalLog(`Upload failed: ${data.detail}`, 'KNOWLEDGE');
      }
    } catch (error) {
      console.error(error);
      addLocalLog(`Error uploading '${file.name}'`, 'SYSTEM');
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  // Helper values for circle meter calculations
  const calculateDashOffset = (percent: number) => {
    const radius = 38;
    const circumference = 2 * Math.PI * radius;
    return circumference - (percent / 100) * circumference;
  };

  return (
    <div className="dashboard-container" id="jarvis-root">
      {/* Title / Header */}
      <header className="dashboard-header" id="jarvis-header">
        <div className="logo-section">
          <div className="logo-icon">J</div>
          <div className="logo-title">
            <h1>J.A.R.V.I.S</h1>
            <p>Artificial Intelligence Operating System</p>
          </div>
        </div>

        <div className="status-badges">
          <div className="badge">
            <span className={`badge-dot ${wsConnected ? 'pulse-green' : 'pulse-red'}`}></span>
            {wsConnected ? 'SERVER ONLINE' : 'SERVER OFFLINE'}
          </div>
          <div className="badge">
            <span className={`badge-dot ${locked ? 'pulse-orange' : 'pulse-green'}`}></span>
            {locked ? 'OS LOCKED' : 'OS UNLOCKED'}
          </div>
        </div>
      </header>

      {/* Main Grid */}
      <main className="dashboard-grid">
        {/* Left Column: Security and Status Controls */}
        <section className="panel" id="panel-security">
          <div className="panel-header">
            <h2>🔒 Security & Camera</h2>
          </div>
          <div className="panel-content">
            <div className="camera-box-wrapper">
              {/* Animated camera scanner background grid */}
              <div style={{ width: '100%', height: '100%', position: 'relative', background: '#111827' }}>
                <svg width="100%" height="100%" xmlns="http://www.w3.org/2000/svg">
                  <defs>
                    <pattern id="grid" width="30" height="30" patternUnits="userSpaceOnUse">
                      <path d="M 30 0 L 0 0 0 30" fill="none" stroke="rgba(99, 102, 241, 0.08)" strokeWidth="1"/>
                    </pattern>
                  </defs>
                  <rect width="100%" height="100%" fill="url(#grid)" />
                </svg>
                
                {/* Visual Lock status badge inside camera feed */}
                <div style={{
                  position: 'absolute',
                  top: '50%',
                  left: '50%',
                  transform: 'translate(-50%, -50%)',
                  textAlign: 'center',
                  zIndex: 2
                }}>
                  <div style={{ fontSize: '3rem', filter: locked ? 'drop-shadow(0 0 10px var(--color-warning))' : 'drop-shadow(0 0 10px var(--color-success))' }}>
                    {locked ? '🔒' : '🔓'}
                  </div>
                  <div style={{
                    fontSize: '0.8rem',
                    letterSpacing: '2px',
                    fontWeight: 800,
                    textTransform: 'uppercase',
                    color: locked ? 'var(--color-warning)' : 'var(--color-success)',
                    marginTop: '8px'
                  }}>
                    {locked ? 'OS Locked' : 'ACCESS ACTIVE'}
                  </div>
                </div>

                {/* Cyber Target Overlays */}
                <div className="camera-overlay-scanning">
                  <div className="scanner-line"></div>
                </div>

                <div className="camera-status-text">
                  <span className="badge-dot pulse-green"></span>
                  CAM0: {locked ? 'STANDBY' : 'SCANNING_COMPLETE'}
                </div>
              </div>
            </div>

            <div className="camera-controls">
              <button className={`btn ${locked ? 'btn-primary' : 'btn-danger'}`} onClick={toggleLockState}>
                {locked ? '🔓 Bypass Lock' : '🔒 Force Lock OS'}
              </button>
              <button className="btn btn-secondary" onClick={triggerFaceVerify}>
                📷 Trigger Face Auth Scan
              </button>
              <button className="btn btn-secondary" onClick={triggerFaceRegister}>
                👤 Register Authorized Face {hasFaceProfile ? '✓' : '(No profile)'}
              </button>
            </div>
            
            <hr style={{ border: 'none', borderTop: '1px solid var(--border-color)', margin: '0.5rem 0' }} />
            
            {/* System health metrics */}
            <div className="stats-metrics-container">
              <div className="metric-card">
                <div className="metric-circle cpu-circle">
                  <svg width="90" height="90">
                    <defs>
                      <linearGradient id="cpuGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                        <stop offset="0%" stopColor="var(--color-cyan)" />
                        <stop offset="100%" stopColor="var(--color-primary)" />
                      </linearGradient>
                    </defs>
                    <circle cx="45" cy="45" r="38" className="bg-ring" />
                    <circle 
                      cx="45" 
                      cy="45" 
                      r="38" 
                      className="val-ring" 
                      strokeDasharray={2 * Math.PI * 38} 
                      strokeDashoffset={calculateDashOffset(cpu)} 
                    />
                  </svg>
                  <div className="metric-value-overlay">{cpu}%</div>
                </div>
                <h3>CPU LOAD</h3>
              </div>

              <div className="metric-card">
                <div className="metric-circle ram-circle">
                  <svg width="90" height="90">
                    <defs>
                      <linearGradient id="ramGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                        <stop offset="0%" stopColor="var(--color-primary)" />
                        <stop offset="100%" stopColor="var(--color-accent)" />
                      </linearGradient>
                    </defs>
                    <circle cx="45" cy="45" r="38" className="bg-ring" />
                    <circle 
                      cx="45" 
                      cy="45" 
                      r="38" 
                      className="val-ring" 
                      strokeDasharray={2 * Math.PI * 38} 
                      strokeDashoffset={calculateDashOffset(ram)} 
                    />
                  </svg>
                  <div className="metric-value-overlay">{ram}%</div>
                </div>
                <h3>RAM USAGE</h3>
              </div>
            </div>
          </div>
        </section>

        {/* Center Column: Assistant Chat Terminal */}
        <section className="panel chat-console-panel" id="panel-chat-console">
          <div className="panel-header">
            <h2>🤖 Jarvis Command Console</h2>
            {isProcessing && (
              <span className="badge" style={{ borderColor: 'var(--color-accent)', color: 'var(--color-accent)' }}>
                {routingInfo ? `ROUTING: ${routingInfo.category}` : 'PROCESSING...'}
              </span>
            )}
          </div>
          
          <div className="panel-content chat-history-area">
            {history.length === 0 && !streamingReply && (
              <div style={{ margin: 'auto', textAlign: 'center', color: 'var(--text-secondary)', padding: '2rem' }}>
                <p style={{ fontSize: '1.2rem', fontWeight: 600, color: '#fff', marginBottom: '8px' }}>SYSTEM WARMUP COMPLETED</p>
                <p style={{ fontSize: '0.85rem' }}>Say "Hey Jarvis" or type a command below to control your computer, write code, or search the web.</p>
              </div>
            )}
            
            {history.map((msg, idx) => (
              <div className={`message-bubble ${msg.role}`} key={idx}>
                <div className="message-header">
                  <span>{msg.role === 'user' ? '👤 USER' : '🎙️ JARVIS'}</span>
                  {msg.category && <span className="message-tag">{msg.category}</span>}
                </div>
                <div className="message-content">
                  {msg.content}
                  
                  {/* Sources widget if RAG or search results exist */}
                  {msg.sources && msg.sources.length > 0 && (
                    <div className="sources-box">
                      <div className="sources-title">Retrieved Reference Data:</div>
                      {msg.sources.map((src: any, sIdx: number) => (
                        <div className="source-item" key={sIdx}>
                          {src.url ? (
                            <a href={src.url} target="_blank" rel="noopener noreferrer" className="source-link">
                              🔗 {src.title || src.url}
                            </a>
                          ) : (
                            `📄 ${src.filename} (Match: ${Math.round(src.similarity * 100)}%)`
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}

            {/* Live Streaming Content (Jarvis Speaking / Typing) */}
            {streamingReply && (
              <div className="message-bubble jarvis">
                <div className="message-header">
                  <span>🎙️ JARVIS</span>
                  {routingInfo && <span className="message-tag">{routingInfo.category}</span>}
                </div>
                <div className="message-content">
                  {streamingReply}
                  <div className="typing-indicator" style={{ display: 'inline-flex', marginLeft: '6px' }}>
                    <span></span>
                    <span></span>
                    <span></span>
                  </div>
                </div>
              </div>
            )}

            <div ref={chatEndRef} />
          </div>

          <div className="chat-input-container">
            <button className="btn btn-secondary" onClick={triggerScreenRead} title="Read Screen OCR" style={{ padding: '0.8rem' }}>
              🖥️ OCR Screen
            </button>
            <input 
              type="text" 
              className="chat-input"
              value={inputText}
              onChange={(e) => setInputText(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleSendMessage()}
              placeholder={locked ? "Jarvis is locked. Authenticate first..." : "Initiate core operating system request..."}
              disabled={locked}
            />
            <button 
              className={`voice-mic-btn ${micActive ? 'active-recording' : ''}`}
              title="Voice Wake Activation State"
              onClick={fetchStatus} /* click to check mic status */
            >
              🎙️
            </button>
            <button className="btn btn-primary" onClick={handleSendMessage} disabled={locked || isProcessing}>
              Send
            </button>
          </div>
        </section>

        {/* Right Column: Local Knowledge Base & Live System logs */}
        <section className="panel" id="panel-knowledge-base">
          <div className="panel-header">
            <h2>📚 Knowledge Base (RAG)</h2>
          </div>
          <div className="panel-content" style={{ gap: '0.8rem' }}>
            <div className="uploader-box" onClick={() => fileInputRef.current?.click()}>
              <div className="uploader-icon">📤</div>
              <h3>Index Document</h3>
              <p>Drag or click to index PDF/text files in vector memory</p>
              {uploading && <p style={{ color: 'var(--color-primary)', fontWeight: 600 }}>Processing vector embeddings...</p>}
              <input 
                type="file" 
                ref={fileInputRef} 
                onChange={handleFileUpload} 
                style={{ display: 'none' }} 
                accept=".pdf,.txt"
                disabled={uploading}
              />
            </div>

            <div className="knowledge-list">
              {uploadedFiles.map((file, idx) => (
                <div className="knowledge-item" key={idx}>
                  <span className="knowledge-name" title={file.name}>📄 {file.name}</span>
                  <span className="knowledge-size">{file.size}</span>
                </div>
              ))}
            </div>

            <hr style={{ border: 'none', borderTop: '1px solid var(--border-color)' }} />
            
            <div style={{ display: 'flex', flexDirection: 'column', flex: 1, minHeight: 0 }}>
              <h3 style={{ fontSize: '0.85rem', color: '#fff', textTransform: 'uppercase', letterSpacing: '1px', marginBottom: '8px' }}>⚡ Background Activity Stream</h3>
              
              <div className="activity-log-stream">
                {logs.map((log, idx) => (
                  <div className="log-line" key={idx}>
                    <span className="log-time">[{log.time}]</span>
                    <span className={`log-category ${log.category.toLowerCase()}`}>{log.category}:</span>
                    <span className="log-text">{log.message}</span>
                  </div>
                ))}
                <div ref={logsEndRef} />
              </div>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
