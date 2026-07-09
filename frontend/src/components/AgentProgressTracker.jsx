import React from 'react';
import {
  Activity,
  Bot,
  CheckCircle2,
  Database,
  FileImage,
  GitBranch,
  Layers,
  Loader2,
  ScanSearch,
  Settings2,
  ShieldCheck,
  XCircle,
} from 'lucide-react';

export const AGENT_STEPS = [
  {
    id: 'upload',
    agent: 'Upload Agent',
    title: 'Upload Image',
    description: 'Securely upload medical image.',
    waitingMessage: 'Waiting for image upload.',
    runningMessage: 'Validating upload...',
    icon: FileImage,
  },
  {
    id: 'preprocess',
    agent: 'Preprocessing Agent',
    title: 'Preprocessing Agent',
    description: 'Enhance quality and normalize.',
    waitingMessage: 'Waiting for upload agent.',
    runningMessage: 'Preparing image for model inference...',
    icon: Settings2,
  },
  {
    id: 'modality',
    agent: 'Modality Classification Agent',
    title: 'Modality Classification',
    description: 'Identify image modality.',
    waitingMessage: 'Waiting for preprocessing result.',
    runningMessage: 'Detecting medical image type...',
    icon: ScanSearch,
  },
  {
    id: 'router',
    agent: 'Model Router Agent',
    title: 'Model Router',
    description: 'Route to the best AI model.',
    waitingMessage: 'Waiting for modality result.',
    runningMessage: 'Selecting the disease model...',
    icon: GitBranch,
  },
  {
    id: 'disease',
    agent: 'Disease Detection Agent',
    title: 'Disease Detection',
    description: 'Detect findings and anomalies.',
    waitingMessage: 'Waiting for routed model.',
    runningMessage: 'Running disease detection model...',
    icon: Activity,
  },
  {
    id: 'fusion',
    agent: 'Evidence Fusion Agent',
    title: 'Evidence Fusion',
    description: 'Combine outputs and aggregate evidence.',
    waitingMessage: 'Waiting for disease prediction.',
    runningMessage: 'Creating Evidence JSON...',
    icon: Layers,
  },
  {
    id: 'vlm',
    agent: 'Medical VLM Agent',
    title: 'Medical VLM',
    description: 'Generate clinical insights and explanations.',
    waitingMessage: 'Waiting for fused evidence.',
    runningMessage: 'Generating safe medical explanation...',
    icon: Bot,
  },
  {
    id: 'result',
    agent: 'Result Generation Agent',
    title: 'Final Result',
    description: 'Deliver AI-assisted clinical result.',
    waitingMessage: 'Waiting for medical explanation.',
    runningMessage: 'Saving case and generating result...',
    icon: CheckCircle2,
  },
];

const iconMap = {
  upload: FileImage,
  preprocess: Settings2,
  modality: ScanSearch,
  router: GitBranch,
  disease: Activity,
  fusion: Database,
  vlm: Bot,
  result: CheckCircle2,
};

function normalizeSteps(steps = []) {
  return AGENT_STEPS.map((base) => {
    const actual = steps.find((item) => item.id === base.id) || {};
    return {
      ...base,
      ...actual,
      status: actual.status || 'waiting',
      message: actual.message || base.waitingMessage,
      output: actual.output || '',
    };
  });
}

function StatusIcon({ status }) {
  if (status === 'running') return <Loader2 className="spin" size={14} />;
  if (status === 'completed') return <CheckCircle2 size={14} />;
  if (status === 'failed') return <XCircle size={14} />;
  return null;
}

function Connector({ status }) {
  return <span className={`agent-connector ${status}`} aria-hidden="true" />;
}

export default function AgentProgressTracker({ steps = [], isRunning = false, finalResult = null, error = '' }) {
  const visibleSteps = normalizeSteps(steps.length ? steps : finalResult?.agent_progress || []);
  const completed = visibleSteps.filter((step) => step.status === 'completed').length;
  const failed = visibleSteps.some((step) => step.status === 'failed');
  const percent = Math.round((completed / visibleSteps.length) * 100);
  const activeIndex = visibleSteps.findIndex((step) => step.status === 'running' || step.status === 'failed');

  return (
    <section className="agent-progress-card" aria-live="polite">
      <div className="agent-progress-head">
        <div>
          <h2>AI Agent Pipeline Progress</h2>
          <p>From uploaded image to clinical AI-assisted result.</p>
        </div>
      </div>

      <div className="agent-progress-meter">
        <strong>Progress: <b>{percent}%</b></strong>
        <div className="agent-progress-bar" aria-label={`Pipeline ${percent}% complete`}>
          <span style={{ width: `${percent}%` }} />
        </div>
      </div>

      {error && <p className="agent-progress-error">{error}</p>}

      <div className="agent-timeline">
        {visibleSteps.map((step, index) => {
          const Icon = iconMap[step.id] || step.icon || FileImage;
          const connectorStatus = step.status === 'completed'
            ? 'completed'
            : index === activeIndex || index === activeIndex - 1
              ? 'running'
              : failed && index >= activeIndex
                ? 'failed'
                : 'waiting';
          return (
            <React.Fragment key={step.id}>
            <article className={`agent-step ${step.status}`}>
              <b className="agent-step-number">{index + 1}</b>
              <div className="agent-step-icon">
                <Icon size={20} />
              </div>
              <div className="agent-step-body">
                <div className="agent-step-title">
                  <strong>{step.title || step.agent}</strong>
                  <span className={`agent-status ${step.status}`}>
                    <StatusIcon status={step.status} />
                    {step.status}
                  </span>
                </div>
                <p>{step.description}</p>
                <small>{step.message}</small>
                {step.output && <output>{step.output}</output>}
              </div>
              <div className="agent-step-state">
                {step.status === 'completed' && <CheckCircle2 size={22} />}
                {step.status === 'running' && <Loader2 className="spin" size={22} />}
                {step.status === 'waiting' && <span />}
                {step.status === 'failed' && <XCircle size={22} />}
              </div>
            </article>
            {index < visibleSteps.length - 1 && <Connector status={connectorStatus} />}
            </React.Fragment>
          );
        })}
      </div>
      <div className="agent-trust-row">
        <span><ShieldCheck size={18} /> Secure</span>
        <i />
        <span>HIPAA-aware workflow</span>
        <i />
        <span>Built for Healthcare</span>
      </div>
    </section>
  );
}
