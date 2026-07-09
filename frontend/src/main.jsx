import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import {
  Activity,
  Brain,
  CalendarClock,
  HeartPulse,
  History,
  ImageUp,
  Loader2,
  LogOut,
  Menu,
  MessageCircle,
  Microscope,
  ScanLine,
  Send,
  ShieldAlert,
  Sparkles,
  Stethoscope,
  UploadCloud,
  UserRound,
  X,
} from 'lucide-react';
import AgentProgressTracker, { AGENT_STEPS } from './components/AgentProgressTracker.jsx';
import DoctorChat from './components/DoctorChat.jsx';
import ThemeToggle from './components/ThemeToggle.jsx';
import './styles.css';
import './styles/theme.css';
import './styles/global.css';
import './styles/dashboard.css';
import './styles/components.css';
import './styles/responsive.css';
import './styles/agentProgress.css';

const API_BASE = import.meta.env.VITE_API_BASE || `${window.location.protocol}//${window.location.hostname}:8000`;
const disclaimer = 'This tool is for AI-assisted screening only and not a final diagnosis. Consult a licensed doctor.';
const modalities = [
  { key: 'skin', title: 'Skin', icon: Microscope },
  { key: 'xray', title: 'X-ray', icon: ScanLine },
  { key: 'ct', title: 'CT', icon: Stethoscope },
  { key: 'mri', title: 'MRI', icon: Brain },
  { key: 'ecg', title: 'ECG', icon: HeartPulse },
];

function pct(value) {
  if (value === null || value === undefined) return '--';
  return `${Math.round(Number(value) * 100)}%`;
}

function riskClass(risk) {
  return `risk ${String(risk || 'medium').toLowerCase()}`;
}

function pipelineSteps(activeId = '', failedId = '', failedMessage = '') {
  const activeIndex = AGENT_STEPS.findIndex((step) => step.id === activeId);
  const failedIndex = AGENT_STEPS.findIndex((step) => step.id === failedId);
  return AGENT_STEPS.map((step, index) => {
    let status = 'waiting';
    let message = step.waitingMessage;
    if (failedId && index === failedIndex) {
      status = 'failed';
      message = failedMessage || 'This agent could not complete.';
    } else if (failedId && index > failedIndex) {
      status = 'waiting';
      message = 'Stopped before this agent.';
    } else if (activeId === 'upload' && step.id === 'upload') {
      status = 'completed';
      message = 'Image uploaded successfully.';
    } else if (activeIndex >= 0 && index < activeIndex) {
      status = 'completed';
      message = step.id === 'upload' ? 'Image uploaded successfully.' : 'Completed.';
    } else if (activeIndex >= 0 && index === activeIndex) {
      status = 'running';
      message = step.runningMessage;
    }
    return { id: step.id, agent: step.agent, status, message, output: '' };
  });
}

function App() {
  const [token, setToken] = useState(localStorage.getItem('med_token') || '');
  const [user, setUser] = useState(null);
  const [theme, setTheme] = useState(localStorage.getItem('vv_theme') || 'light');
  const [authMode, setAuthMode] = useState('login');
  const [authError, setAuthError] = useState('');
  const [cases, setCases] = useState([]);
  const [preScreenings, setPreScreenings] = useState([]);
  const [doctorReplies, setDoctorReplies] = useState([]);
  const [selectedCase, setSelectedCase] = useState(null);
  const [doctorCase, setDoctorCase] = useState(null);
  const [pending, setPending] = useState([]);
  const [sidebarOpen, setSidebarOpen] = useState(false);

  useEffect(() => {
    if (token) loadMe();
  }, [token]);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem('vv_theme', theme);
  }, [theme]);

  useEffect(() => {
    if (!user) return;
    if (user.role === 'patient') fetchPatientCases();
    if (user.role === 'doctor') fetchPending();
  }, [user]);

  useEffect(() => {
    if (!sidebarOpen) return;
    function closeOnEscape(event) {
      if (event.key === 'Escape') setSidebarOpen(false);
    }
    window.addEventListener('keydown', closeOnEscape);
    return () => window.removeEventListener('keydown', closeOnEscape);
  }, [sidebarOpen]);

  function authHeaders() {
    return { Authorization: `Bearer ${token}` };
  }

  async function api(path, options = {}) {
    const headers = { ...(options.headers || {}), ...(token ? authHeaders() : {}) };
    const response = await fetch(`${API_BASE}${path}`, { ...options, headers });
    if (!response.ok) throw new Error(await response.text());
    return response.json();
  }

  async function loadMe() {
    try {
      const data = await api('/auth/me');
      setUser(data);
    } catch {
      localStorage.removeItem('med_token');
      setToken('');
      setUser(null);
    }
  }

  async function submitAuth(event) {
    event.preventDefault();
    setAuthError('');
    const form = new FormData(event.currentTarget);
    const body = Object.fromEntries(form.entries());
    if (authMode === 'login') {
      delete body.name; delete body.email; delete body.age; delete body.gender; delete body.height; delete body.weight;
    } else {
      body.role = 'patient';
      body.email = String(body.email || '').trim().toLowerCase();
      if (!body.age) delete body.age;
      if (!body.gender) delete body.gender;
      if (!body.height) delete body.height;
      if (!body.weight) delete body.weight;
    }
    try {
      const data = await api(authMode === 'login' ? '/auth/login' : '/auth/signup', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      localStorage.setItem('med_token', data.access_token);
      setToken(data.access_token);
      setUser(data.user);
    } catch (err) {
      setAuthError(err.message);
    }
  }

  function logout() {
    localStorage.removeItem('med_token');
    setToken('');
    setUser(null);
    setCases([]);
    setSelectedCase(null);
    setDoctorCase(null);
  }

  async function fetchPatientCases() {
    const data = await api('/patient/cases');
    setCases(data.cases || []);
    setPreScreenings(data.pre_screening_queries || []);
    setDoctorReplies(data.doctor_replies || []);
  }

  async function openPatientCase(caseId) {
    const data = await api(`/patient/case/${caseId}`);
    setSelectedCase(data);
  }

  async function fetchPending() {
    const data = await api('/doctor/pending-consultations');
    setPending(data.consultations || []);
  }

  async function openDoctorCase(caseId) {
    const data = await api(`/doctor/case/${caseId}`);
    setDoctorCase(data);
  }

  if (!user) {
    return <AuthScreen mode={authMode} setMode={setAuthMode} onSubmit={submitAuth} error={authError} theme={theme} setTheme={setTheme} />;
  }

  return (
    <main className={`app-shell ${sidebarOpen ? 'sidebar-open' : ''}`}>
      <MobileNavbar
        user={user}
        theme={theme}
        setTheme={setTheme}
        onMenu={() => setSidebarOpen(true)}
      />
      <button
        className="sidebar-overlay"
        aria-label="Close navigation menu"
        onClick={() => setSidebarOpen(false)}
      />
      <aside className="sidebar" aria-label="Main navigation">
        <button className="side-close" aria-label="Close navigation menu" onClick={() => setSidebarOpen(false)}>
          <X size={18} />
        </button>
        <div className="brand">
          <div className="brand-mark"><ShieldAlert size={21} /></div>
          <div>
            <strong>VaidyaVision</strong>
            <span>{user.role === 'doctor' ? 'Doctor consultation desk' : 'Patient screening workspace'}</span>
          </div>
        </div>
        <nav className="nav-list">
          <button className="nav-item active" onClick={() => setSidebarOpen(false)}><Activity size={17} /> Dashboard</button>
          <button className="nav-item" onClick={() => setSidebarOpen(false)}><History size={17} /> History</button>
          <button className="nav-item" onClick={() => setSidebarOpen(false)}><MessageCircle size={17} /> Q&A</button>
        </nav>
        <section className="tip">
          <UserRound size={18} />
          <strong>{user.name}</strong>
          <p>{user.email}<br />Role: {user.role}</p>
          <button className="ghost full" onClick={logout}><LogOut size={16} /> Logout</button>
          <ThemeToggle theme={theme} setTheme={setTheme} full />
        </section>
      </aside>

      {user.role === 'patient' ? (
        <PatientDashboard
          api={api}
          cases={cases}
          preScreenings={preScreenings}
          doctorReplies={doctorReplies}
          refreshCases={fetchPatientCases}
          selectedCase={selectedCase}
          setSelectedCase={setSelectedCase}
          openPatientCase={openPatientCase}
          user={user}
        />
      ) : (
        <DoctorDashboard
          api={api}
          pending={pending}
          refreshPending={fetchPending}
          doctorCase={doctorCase}
          openDoctorCase={openDoctorCase}
          user={user}
        />
      )}
    </main>
  );
}

function MobileNavbar({ user, theme, setTheme, onMenu }) {
  return (
    <header className="mobile-navbar">
      <button className="icon-button menu-button" aria-label="Open navigation menu" onClick={onMenu}>
        <Menu size={20} />
      </button>
      <div className="brand compact-brand">
        <div className="brand-mark"><ShieldAlert size={19} /></div>
        <div>
          <strong>VaidyaVision</strong>
          <span>{user.role === 'doctor' ? 'Doctor desk' : 'Patient dashboard'}</span>
        </div>
      </div>
      <ThemeToggle theme={theme} setTheme={setTheme} />
    </header>
  );
}

function AuthScreen({ mode, setMode, onSubmit, error, theme, setTheme }) {
  return (
    <main className="auth-shell vv-auth-shell">
      <nav className="vv-auth-nav">
        <div className="brand">
          <div className="brand-mark"><ShieldAlert size={22} /></div>
          <div><strong>MediAssist AI</strong><span>VaidyaVision care workspace</span></div>
        </div>
        <ThemeToggle theme={theme} setTheme={setTheme} />
      </nav>
      <section className="vv-auth-layout">
        <div className="vv-auth-copy">
          <p className="eyebrow">Secure access</p>
          <h1>MediAssist AI</h1>
          <p>Patient screening, classification-agent routing, Gemini explanation, and doctor consultation in one workspace.</p>
        </div>
        <section className="auth-card vv-auth-card">
          <div className="auth-tabs">
            <button type="button" className={mode === 'login' ? 'active' : ''} onClick={() => setMode('login')}>Login</button>
            <button type="button" className={mode === 'signup' ? 'active' : ''} onClick={() => setMode('signup')}>Register</button>
          </div>
          <form className="auth-form" onSubmit={onSubmit}>
            {mode === 'signup' && (
              <>
                <input name="email" type="email" placeholder="UserID / Email" required />
                <input name="name" placeholder="Full name" required />
              </>
            )}
            {mode === 'login' && (
              <>
                <select name="role" defaultValue="patient">
                  <option value="patient">Patient</option>
                  <option value="doctor">Doctor</option>
                </select>
                <input name="identifier" placeholder="UserID / DoctorID" required />
              </>
            )}
            <input name="password" type="password" placeholder="Password" required minLength={6} />
            {mode === 'signup' && (
              <>
                <div className="auth-form-row">
                  <input name="age" placeholder="Age" />
                  <select name="gender" defaultValue="">
                    <option value="">Gender</option>
                    <option value="female">Female</option>
                    <option value="male">Male</option>
                    <option value="other">Other</option>
                  </select>
                </div>
                <div className="auth-form-row">
                  <input name="height" placeholder="Height optional" />
                  <input name="weight" placeholder="Weight optional" />
                </div>
              </>
            )}
            <button className="primary">{mode === 'login' ? 'Login' : 'Create account'}</button>
            {error && <p className="error">{error}</p>}
          </form>
          <p className="disclaimer">{disclaimer}</p>
        </section>
      </section>
    </main>
  );
}

function PatientDashboard({ api, cases, preScreenings, doctorReplies, refreshCases, selectedCase, setSelectedCase, openPatientCase, user }) {
  const [startMode, setStartMode] = useState('upload');
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState('');
  const [symptoms, setSymptoms] = useState('');
  const [reportText, setReportText] = useState('');
  const [manualModality, setManualModality] = useState('');
  const [result, setResult] = useState(null);
  const [preQuery, setPreQuery] = useState('');
  const [preAge, setPreAge] = useState('');
  const [preGender, setPreGender] = useState('');
  const [preDuration, setPreDuration] = useState('');
  const [preResult, setPreResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [step, setStep] = useState('');
  const [agentSteps, setAgentSteps] = useState([]);
  const [error, setError] = useState('');
  const fileRef = useRef(null);

  useEffect(() => {
    if (!file) return setPreview('');
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  async function analyze(useManual = false) {
    if (!file) return setError('Upload an image first.');
    if (useManual && !manualModality) return setError('Select verified image type.');
    setLoading(true); setError(''); setStep('Upload Agent'); setAgentSteps(pipelineSteps('upload'));
    const timers = [
      setTimeout(() => { setStep('Preprocessing Agent'); setAgentSteps(pipelineSteps('preprocess')); }, 500),
      setTimeout(() => { setStep('Modality Classification Agent'); setAgentSteps(pipelineSteps('modality')); }, 1500),
      setTimeout(() => { setStep('Model Router Agent'); setAgentSteps(pipelineSteps('router')); }, 2500),
      setTimeout(() => { setStep('Disease Detection Agent'); setAgentSteps(pipelineSteps('disease')); }, 3500),
      setTimeout(() => { setStep('Evidence Fusion Agent'); setAgentSteps(pipelineSteps('fusion')); }, 4500),
      setTimeout(() => { setStep('Medical VLM Agent'); setAgentSteps(pipelineSteps('vlm')); }, 5500),
    ];
    const form = new FormData();
    form.append('file', file);
    if (symptoms) form.append('symptoms', symptoms);
    if (reportText) form.append('report_text', reportText);
    if (useManual) form.append('manual_modality', manualModality);
    try {
      const data = await api('/predict', { method: 'POST', body: form });
      setResult(data);
      setStep('Result Generation Agent');
      setAgentSteps(data.agent_progress || pipelineSteps('result'));
      if (data.case_id) {
        await refreshCases();
        await openPatientCase(data.case_id);
      }
    } catch (err) {
      setAgentSteps((current) => current.length ? current.map((item) => item.status === 'running' ? { ...item, status: 'failed', message: err.message } : item) : pipelineSteps('upload', 'upload', err.message));
      setError(err.message);
    } finally {
      timers.forEach(clearTimeout);
      setLoading(false); setStep('');
    }
  }

  async function submitPreScreening() {
    if (!preQuery.trim()) return setError('Describe your symptoms or concern first.');
    setLoading(true); setError(''); setStep('Asking Gemini pre-screening assistant');
    try {
      const data = await api('/pre-screening-query', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: preQuery, age: preAge, gender: preGender, duration: preDuration }),
      });
      setPreResult(data);
      await refreshCases();
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false); setStep('');
    }
  }

  return (
    <>
      <section className="workspace">
        <header className="topbar">
          <div>
            <p className="eyebrow">Patient Interface</p>
            <h1>Hello, {user.name}</h1>
            <p className="topbar-subtitle">How can I help you today?</p>
          </div>
          <button className="ghost" onClick={() => { setResult(null); setSelectedCase(null); setPreResult(null); setAgentSteps([]); setStartMode('upload'); }}>New Chat</button>
        </header>
        <div className="grid">
          <section className="panel">
            <div className="panel-heading"><span>Describe your health concern</span></div>
            <div className="choice-grid">
              <button className={startMode === 'upload' ? 'choice-card selected' : 'choice-card'} onClick={() => setStartMode('upload')}>
                <ImageUp size={26} />
                <strong>Upload Image / PDF / DOCX</strong>
                <small>Classification agent routes the file to the correct medical agent.</small>
              </button>
              <button className={startMode === 'symptoms' ? 'choice-card selected' : 'choice-card'} onClick={() => setStartMode('symptoms')}>
                <MessageCircle size={26} />
                <strong>Enter medical query</strong>
                <small>Use Gemini pre-screening when you do not have an image yet.</small>
              </button>
            </div>
          </section>

          {startMode === 'symptoms' && (
            <section className="panel upload-panel">
              <div className="panel-heading"><span>Symptom Query Section</span></div>
              <div className="model-zone">
                <label className="field-label">Symptoms / Query<textarea value={preQuery} onChange={(e) => setPreQuery(e.target.value)} placeholder="Example: I have chest pain and breathing difficulty..." /></label>
                <div className="mini-grid">
                  <label className="field-label">Age<input value={preAge} onChange={(e) => setPreAge(e.target.value)} placeholder="Optional" /></label>
                  <label className="field-label">Gender<input value={preGender} onChange={(e) => setPreGender(e.target.value)} placeholder="Optional" /></label>
                  <label className="field-label">Duration<input value={preDuration} onChange={(e) => setPreDuration(e.target.value)} placeholder="Optional" /></label>
                </div>
                <button className="primary" disabled={loading} onClick={submitPreScreening}>
                  {loading ? <Loader2 className="spin" size={18} /> : <Sparkles size={18} />} {loading ? step : 'Ask Gemini Medical Query Assistant'}
                </button>
                {error && <p className="error">{error}</p>}
              </div>
            </section>
          )}

          {startMode === 'symptoms' && <PreScreeningResult result={preResult} onUploadLater={() => setStartMode('upload')} />}

          {startMode === 'upload' && (
          <section className="panel upload-panel">
            <div className="panel-heading"><span>1. Upload & Context</span></div>
            <div className="analysis-row">
              <button className="dropzone" onClick={() => fileRef.current?.click()}>
                {preview ? <img src={preview} alt="Upload preview" /> : <UploadCloud size={44} />}
                <span>{file?.name || 'Drop or click to upload image'}</span>
                <small>X-ray, CT, MRI, ECG, skin images</small>
              </button>
              <input ref={fileRef} type="file" accept="image/*" hidden onChange={(event) => { setFile(event.target.files?.[0] || null); setResult(null); setAgentSteps([]); }} />
              <div className="model-zone">
                <label className="field-label">Symptoms<input value={symptoms} onChange={(e) => setSymptoms(e.target.value)} placeholder="Optional symptoms" /></label>
                <label className="field-label">Report text<textarea value={reportText} onChange={(e) => setReportText(e.target.value)} placeholder="Optional report text" /></label>
                {result?.requires_manual_verification && (
                  <div className="manual-box">
                    <span className="zone-label">Manual image type verification</span>
                    <select value={manualModality} onChange={(e) => setManualModality(e.target.value)}>
                      <option value="">Select modality</option>
                      {modalities.map((m) => <option key={m.key} value={m.key}>{m.title}</option>)}
                    </select>
                    <div className="model-grid">
                      {modalities.map(({ key, title, icon: Icon }) => (
                        <button key={key} className={manualModality === key ? 'model-card selected' : 'model-card'} onClick={() => setManualModality(key)}>
                          <Icon size={22} /><strong>{title}</strong>
                        </button>
                      ))}
                    </div>
                  </div>
                )}
                <button className="primary start-session-button" disabled={loading} onClick={() => analyze(Boolean(result?.requires_manual_verification))}>
                  {loading ? <Loader2 className="spin" size={18} /> : <Sparkles size={18} />} {loading ? step : result?.requires_manual_verification ? 'Analyze verified type' : 'Analyze'}
                </button>
                {error && <p className="error">{error}</p>}
              </div>
            </div>
          </section>
          )}
          {startMode === 'upload' && (loading || agentSteps.length > 0 || result?.agent_progress) && (
            <AgentProgressTracker steps={agentSteps.length ? agentSteps : result?.agent_progress || []} isRunning={loading} finalResult={result} error={error} />
          )}
          {startMode === 'upload' && (
            <ResultPanel result={selectedCase || result} preview={preview} />
          )}
          <ExampleQueries setStartMode={setStartMode} setSymptoms={setSymptoms} />
          <HowItWorks />
        </div>
      </section>
      <aside className="right-rail">
        <PatientHistory cases={cases} preScreenings={preScreenings} doctorReplies={doctorReplies} openCase={openPatientCase} />
        <CaseQA api={api} caseData={selectedCase} reloadCase={selectedCase ? () => openPatientCase(selectedCase.case_id) : null} user={user} />
      </aside>
    </>
  );
}

function ExampleQueries({ setStartMode, setSymptoms }) {
  const queries = [
    'Analyze my MRI scan',
    'What does my X-Ray show?',
    'Check this ECG report',
    'Skin cancer detection',
    'CT scan analysis',
    'General health query',
  ];
  return (
    <section className="panel example-panel">
      <div className="panel-heading"><span>Example Queries</span></div>
      <div className="example-query-grid">
        {queries.map((query) => (
          <button
            key={query}
            type="button"
            onClick={() => {
              setStartMode(query === 'General health query' ? 'symptoms' : 'upload');
              setSymptoms(query);
            }}
          >
            {query}
          </button>
        ))}
      </div>
    </section>
  );
}

function HowItWorks() {
  const steps = [
    ['1', 'Upload / Ask', 'Share medical files or query'],
    ['2', 'AI Analysis', 'Agents analyze your input'],
    ['3', 'Get Explanation', 'Receive medical explanation'],
    ['4', 'Consult Doctor', 'Connect with a specialist'],
  ];
  return (
    <section className="panel how-panel">
      <div className="panel-heading"><span>How it works</span></div>
      <div className="how-steps">
        {steps.map(([number, title, text]) => (
          <article key={number}>
            <b>{number}</b>
            <strong>{title}</strong>
            <small>{text}</small>
          </article>
        ))}
      </div>
    </section>
  );
}

function PreScreeningResult({ result, onUploadLater }) {
  return (
    <section className="panel explanation-panel">
      <div className="panel-heading">
        <span>Pre-screening Result</span>
        {result && <b className={result.supported ? 'risk low' : 'risk high'}>{result.supported ? 'Supported' : 'Not Supported'}</b>}
      </div>
      {!result && <article className="explanation-text">Describe symptoms to receive safe VaidyaVision pre-screening guidance.</article>}
      {result && (
        <div className="pre-result">
          {!result.supported ? (
            <article className="explanation-text">{result.message}</article>
          ) : (
            <>
              <Metric label="Matched Category" value={result.matched_category || '--'} />
              <Metric label="Possible Concern" value={result.possible_concern || '--'} />
              <Metric label="Suggested Test" value={result.suggested_test || '--'} />
              <Metric label="Suggested Specialist" value={result.suggested_specialist || '--'} />
              <div className="info-block"><strong>Red flags</strong><p>{(result.red_flags || []).join(', ') || '--'}</p></div>
              <div className="info-block"><strong>Next step</strong><p>{result.next_step || '--'}</p></div>
            </>
          )}
          <p className="disclaimer">{result.disclaimer || 'This is AI-assisted guidance only and not a final diagnosis. Consult a licensed doctor.'}</p>
          <button className="ghost" onClick={onUploadLater}>Upload reports/images later for analysis</button>
          <button className="ghost secondary" onClick={() => alert('Please upload reports/images first to create a case for real doctor review.')}>Ask Real Doctor</button>
        </div>
      )}
    </section>
  );
}

function ResultPanel({ result, preview }) {
  return (
    <>
      <section className="panel result-panel">
        <div className="panel-heading"><span>2. Result</span>{result?.risk_level && <b className={riskClass(result.risk_level)}>{result.risk_level}</b>}</div>
        <div className="result-layout">
          <div className="result-preview">{preview ? <img src={preview} alt="Analyzed preview" /> : <ScanLine size={50} />}</div>
          <div className="metrics">
            <Metric label="Detected Modality" value={result?.modality || '--'} />
            <Metric label="Modality Confidence" value={pct(result?.modality_confidence)} />
            <Metric label="Disease Prediction" value={result?.disease_prediction || '--'} />
            <Metric label="Disease Confidence" value={pct(result?.disease_confidence)} />
            <Metric label="Risk Level" value={result?.risk_level || '--'} badge={result?.risk_level} />
            {result?.message && <p className="warning">{result.message}</p>}
          </div>
        </div>
      </section>
      <section className="panel explanation-panel">
        <div className="panel-heading"><span>3. AI Assistant Response</span></div>
        <article className="explanation-text">{result?.vlm_explanation || 'Run analysis to generate AI screening explanation.'}</article>
        <p className="disclaimer">{result?.disclaimer || disclaimer}</p>
      </section>
    </>
  );
}

function PatientHistory({ cases, preScreenings, doctorReplies, openCase }) {
  return (
    <section className="history-panel">
      <div className="panel-heading"><span>Patient Dashboard History</span></div>
      <h3>Previous pre-screening queries</h3>
      <div className="case-list">
        {preScreenings.map((item) => (
          <div key={item.id} className="case-card static">
            <CalendarClock size={16} />
            <span><strong>{item.response?.matched_category || item.matched_category}</strong><small>{item.query}</small></span>
            <b className={item.supported ? 'risk low' : 'risk high'}>{item.supported ? 'Supported' : 'Out of scope'}</b>
          </div>
        ))}
        {!preScreenings.length && <p className="muted">No pre-screening queries yet.</p>}
      </div>
      <h3>Previous image analysis cases</h3>
      <div className="case-list">
        {cases.map((item) => (
          <button key={item.case_id} className="case-card" onClick={() => openCase(item.case_id)}>
            <CalendarClock size={16} />
            <span><strong>{item.case_id.slice(0, 8)} - {item.modality}</strong><small>{item.disease_prediction} - {pct(item.disease_confidence)}</small></span>
            <b className={riskClass(item.risk_level)}>{item.risk_level}</b>
          </button>
        ))}
        {!cases.length && <p className="muted">No saved cases yet.</p>}
      </div>
      <h3>Doctor replies</h3>
      <div className="case-list">
        {doctorReplies.map((item) => (
          <div key={item.consultation_id} className="case-card static">
            <MessageCircle size={16} />
            <span><strong>{item.status}</strong><small>{item.latest_message || item.question}</small></span>
          </div>
        ))}
        {!doctorReplies.length && <p className="muted">No doctor replies yet.</p>}
      </div>
    </section>
  );
}

function CaseQA({ api, caseData, reloadCase, user }) {
  const [aiQuestion, setAiQuestion] = useState('');
  const [doctorQuestion, setDoctorQuestion] = useState('');
  const [busy, setBusy] = useState('');
  const doctorThread = caseData?.doctor_consultations?.[0] || null;

  async function askAI() {
    if (!caseData || !aiQuestion.trim()) return;
    setBusy('ai');
    await api('/ai-chat', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ case_id: caseData.case_id, question: aiQuestion }) });
    setAiQuestion('');
    await reloadCase?.();
    setBusy('');
  }

  async function askDoctor() {
    if (!caseData || !doctorQuestion.trim()) return;
    setBusy('doctor');
    await api('/doctor/request', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ case_id: caseData.case_id, message: doctorQuestion }) });
    setDoctorQuestion('');
    await reloadCase?.();
    setBusy('');
  }

  return (
    <section className="chat-panel">
      <div className="panel-heading"><span>Q&A</span></div>
      {!caseData && <p className="muted">Open a case to ask questions.</p>}
      {caseData && (
        <>
          <h3>Ask AI Assistant</h3>
          <div className="chat-feed compact">
            {(caseData.ai_chats || []).map((chat) => (
              <React.Fragment key={chat.id}>
                <div className="bubble user">{chat.question}</div>
                <div className="bubble assistant"><strong>AI Assistant Response</strong><br />{chat.answer}</div>
              </React.Fragment>
            ))}
          </div>
          <div className="chat-input"><input value={aiQuestion} onChange={(e) => setAiQuestion(e.target.value)} placeholder="Ask the AI assistant..." /><button onClick={askAI}>{busy === 'ai' ? <Loader2 className="spin" size={17} /> : <Send size={17} />}</button></div>
          <h3>Ask Real Doctor</h3>
          {!doctorThread && <div className="doctor-connect"><strong>Connect with a real doctor</strong><p>Describe what you want the doctor to review. One active consultation thread will be created for this case.</p></div>}
          {doctorThread ? (
            <DoctorChat consultationId={doctorThread.consultation_id} currentUserRole={user.role} currentUserId={user.id} />
          ) : (
            <div className="chat-input"><input value={doctorQuestion} onChange={(e) => setDoctorQuestion(e.target.value)} placeholder={doctorThread ? 'Add message to doctor thread...' : 'Describe what you want the doctor to review...'} /><button onClick={askDoctor}>{busy === 'doctor' ? <Loader2 className="spin" size={17} /> : <Send size={17} />}</button></div>
          )}
        </>
      )}
    </section>
  );
}

function DoctorDashboard({ api, pending, refreshPending, doctorCase, openDoctorCase, user }) {
  const activeConsultation = doctorCase?.consultations?.find((item) => ['pending', 'accepted', 'replied'].includes(item.status)) || doctorCase?.consultations?.[0];
  const stats = {
    pending: pending.filter((item) => item.status === 'pending').length || pending.length,
    accepted: pending.filter((item) => item.status === 'accepted').length,
    replied: pending.filter((item) => item.status === 'replied').length,
    closed: pending.filter((item) => item.status === 'closed').length,
  };

  async function acceptAndReview(consultation) {
    await api('/doctor/accept', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ consultation_id: consultation.consultation_id }),
    });
    await refreshPending();
    await openDoctorCase(consultation.case_id);
  }

  async function closeThread() {
    if (!activeConsultation) return;
    await api('/doctor/close', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ consultation_id: activeConsultation.consultation_id }) });
    await refreshPending();
    await openDoctorCase(activeConsultation.case_id);
  }

  return (
    <>
      <section className="workspace">
        <header className="topbar"><div><p className="eyebrow">Doctor Dashboard</p><h1>Review patient queries</h1><p className="topbar-subtitle">Manage consultation queue and active chat sessions.</p></div></header>
        <div className="grid">
          <section className="stats-grid">
            <article className="stat-card"><span>Pending</span><strong>{stats.pending}</strong><small>Consultations</small></article>
            <article className="stat-card"><span>Accepted</span><strong>{stats.accepted}</strong><small>Cases</small></article>
            <article className="stat-card"><span>Replied</span><strong>{stats.replied}</strong><small>Cases</small></article>
            <article className="stat-card"><span>Closed</span><strong>{stats.closed}</strong><small>Cases</small></article>
          </section>
          <section className="panel">
            <div className="panel-heading"><span>Patient Queries</span><button className="ghost" onClick={refreshPending}>Refresh</button></div>
            <div className="case-list doctor-list">
              {pending.map((item) => (
                <div key={item.consultation_id} className="case-card consultation-card">
                  <CalendarClock size={16} />
                  <span><strong>{item.patient_name || 'Patient'} - {item.case?.modality || item.modality}</strong><small>{item.case?.disease_prediction || item.disease_prediction} - {item.question}</small></span>
                  <b className={`status-badge ${item.status}`}>{item.status}</b>
                  <button className="ghost" onClick={() => acceptAndReview(item)}>Accept & Review</button>
                </div>
              ))}
              {!pending.length && <div className="empty-state"><MessageCircle size={22} /><strong>No pending consultations</strong><p>New doctor review requests will appear here.</p></div>}
            </div>
          </section>
          {doctorCase ? (
            <ResultPanel result={doctorCase} preview={doctorCase?.image_path ? `${API_BASE}${doctorCase.image_path}` : ''} />
          ) : (
            <section className="panel compact-placeholder">
              <div className="panel-heading"><span>Case Preview</span></div>
              <div className="empty-state"><ScanLine size={24} /><strong>Select a consultation</strong><p>Open a pending request to review image, model output, symptoms, and chat.</p></div>
            </section>
          )}
        </div>
      </section>
      <aside className="right-rail">
        <section className="chat-panel">
          <div className="panel-heading"><span>Doctor Case Review</span></div>
          {!doctorCase && <p className="muted">Open a pending case.</p>}
          {doctorCase && (
            <>
              <div className="info-block"><strong>Symptoms</strong><p>{doctorCase.symptoms || 'Not provided'}</p></div>
              <div className="info-block"><strong>Report Text</strong><p>{doctorCase.report_text || 'Not provided'}</p></div>
              <div className="info-block"><strong>Consultation Status</strong><p>{activeConsultation?.status || '--'}</p></div>
              {activeConsultation && <DoctorChat consultationId={activeConsultation.consultation_id} currentUserRole={user.role} currentUserId={user.id} />}
              <div className="chat-feed compact">
                {(doctorCase.ai_chats || []).map((chat) => <div className="bubble assistant" key={chat.id}><strong>Previous AI Q&A</strong><br />Q: {chat.question}<br />A: {chat.answer}</div>)}
              </div>
              {activeConsultation?.status !== 'closed' && <button className="ghost full" onClick={closeThread}>Close Consultation</button>}
            </>
          )}
        </section>
      </aside>
    </>
  );
}

function Metric({ label, value, badge }) {
  return <div className="metric"><span>{label}</span>{badge ? <b className={riskClass(badge)}>{value}</b> : <strong>{value}</strong>}</div>;
}

createRoot(document.getElementById('root')).render(<App />);
