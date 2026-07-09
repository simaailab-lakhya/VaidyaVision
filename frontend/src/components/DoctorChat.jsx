import React, { useEffect, useRef, useState } from 'react';
import { Loader2, RefreshCw, Send } from 'lucide-react';

const API_BASE = import.meta.env.VITE_API_BASE || `${window.location.protocol}//${window.location.hostname}:8000`;

function statusText(status) {
  if (status === 'pending') return 'Waiting for doctor to accept. Your messages are visible to doctors.';
  if (status === 'accepted') return 'Doctor accepted this case. Continue chatting here.';
  if (status === 'replied') return 'Doctor has replied. Continue chatting here.';
  if (status === 'closed') return 'Consultation closed. Chat history is read-only.';
  return 'No messages yet. Start the consultation.';
}

function formatTime(value) {
  if (!value) return '';
  try {
    return new Date(value).toLocaleString();
  } catch {
    return value;
  }
}

export default function DoctorChat({ consultationId, currentUserRole, currentUserId }) {
  const [thread, setThread] = useState(null);
  const [message, setMessage] = useState('');
  const [loading, setLoading] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const feedRef = useRef(null);

  async function request(path, options = {}) {
    const token = localStorage.getItem('med_token') || '';
    const response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers: {
        ...(options.headers || {}),
        Authorization: `Bearer ${token}`,
      },
    });
    if (!response.ok) throw new Error(await response.text());
    return response.json();
  }

  async function loadThread(silent = false) {
    if (!consultationId) return;
    if (!silent) setLoading(true);
    setError('');
    try {
      const data = await request(`/doctor/chat/${consultationId}`);
      setThread(data);
    } catch (err) {
      setError(err.message || 'Unable to load chat.');
    } finally {
      if (!silent) setLoading(false);
    }
  }

  async function sendMessage() {
    const clean = message.trim();
    if (!clean || !consultationId || thread?.status === 'closed') return;
    setSending(true);
    setError('');
    try {
      const data = await request('/doctor/chat/send', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ consultation_id: consultationId, message: clean }),
      });
      setThread(data);
      setMessage('');
    } catch (err) {
      setError(err.message || 'Unable to send message.');
    } finally {
      setSending(false);
    }
  }

  useEffect(() => {
    loadThread();
    const timer = window.setInterval(() => loadThread(true), 3000);
    return () => window.clearInterval(timer);
  }, [consultationId]);

  useEffect(() => {
    if (feedRef.current) {
      feedRef.current.scrollTop = feedRef.current.scrollHeight;
    }
  }, [thread?.messages?.length]);

  const status = thread?.status || 'pending';
  const messages = thread?.messages || [];
  const inputDisabled = status === 'closed' || (currentUserRole === 'doctor' && status === 'pending');

  return (
    <section className="doctor-chat-card">
      <div className="doctor-chat-header">
        <div>
          <strong>Real Doctor Chat</strong>
          <p>{statusText(status)}</p>
        </div>
        <div className="doctor-chat-actions">
          <b className={`status-badge ${status}`}>{status}</b>
          <button className="icon-button" onClick={() => loadThread()} title="Refresh chat">
            {loading ? <Loader2 className="spin" size={16} /> : <RefreshCw size={16} />}
          </button>
        </div>
      </div>

      {error && <p className="error">{error}</p>}

      <div className="doctor-chat-feed" ref={feedRef}>
        {loading && !thread && <p className="muted">Loading chat...</p>}
        {!loading && !messages.length && <p className="muted">No messages yet. Start the consultation.</p>}
        {messages.map((item) => {
          const isMine = item.sender_id === currentUserId || item.sender_role === currentUserRole;
          return (
            <div key={item.id} className={`doctor-message ${isMine ? 'mine' : 'theirs'}`}>
              <div className="doctor-message-bubble">
                <strong>{item.sender_role === 'doctor' ? 'Doctor' : 'Patient'}</strong>
                <p>{item.message}</p>
                <small>{formatTime(item.created_at)}</small>
              </div>
            </div>
          );
        })}
      </div>

      <div className="doctor-chat-input">
        <input
          value={message}
          disabled={inputDisabled}
          onChange={(event) => setMessage(event.target.value)}
          onKeyDown={(event) => event.key === 'Enter' && sendMessage()}
          placeholder={inputDisabled ? statusText(status) : 'Type a message...'}
        />
        <button onClick={sendMessage} disabled={inputDisabled || sending}>
          {sending ? <Loader2 className="spin" size={17} /> : <Send size={17} />}
        </button>
      </div>
    </section>
  );
}
