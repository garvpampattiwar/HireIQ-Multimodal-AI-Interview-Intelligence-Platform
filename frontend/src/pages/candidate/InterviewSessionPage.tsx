import { useCallback, useEffect, useRef, useState } from 'react';
import { useParams } from 'react-router-dom';
import { apiRequest, uploadAudioWithRetry } from '../../api/client';
import { Layout } from '../../components/Layout';
import { PipelineLog } from '../../components/PipelineLog';
import { StatusBadge } from '../../components/StatusBadge';
import { WaveformCanvas } from '../../components/WaveformCanvas';
import { PublicSession, PublicSessionStatus } from '../../types';

type Stage = 'loading' | 'mic_check' | 'interview' | 'completed' | 'error';

export default function InterviewSessionPage() {
  const { token = '' } = useParams();
  const [stage, setStage] = useState<Stage>('loading');
  const [session, setSession] = useState<PublicSession | null>(null);
  const [statusData, setStatusData] = useState<PublicSessionStatus | null>(null);
  const [error, setError] = useState('');
  const [qIndex, setQIndex] = useState(0);

  // Mic & MediaRecorder state
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [micReady, setMicReady] = useState(false);
  const [recording, setRecording] = useState(false);
  const [recordedBlob, setRecordedBlob] = useState<Blob | null>(null);
  const [remainingSec, setRemainingSec] = useState(180);
  const [uploading, setUploading] = useState(false);
  const [retryNote, setRetryNote] = useState('');
  const [submittedIds, setSubmittedIds] = useState<Set<string>>(new Set());

  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  const loadSession = useCallback(async () => {
    try {
      const data = await apiRequest<PublicSession>(`/public/sessions/${encodeURIComponent(token)}`);
      setSession(data);
      const already = new Set(data.questions.filter((q) => q.submitted).map((q) => q.id));
      setSubmittedIds(already);
      const firstUnsent = data.questions.findIndex((q) => !q.submitted);
      if (firstUnsent >= 0) setQIndex(firstUnsent);
      if (data.status === 'completed' || data.status === 'processing' || data.status === 'manual_review') {
        setStage('completed');
      } else {
        setStage('mic_check');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load interview session');
      setStage('error');
    }
  }, [token]);

  useEffect(() => {
    loadSession();
  }, [loadSession]);

  // Real task status polling (every 2.5s while active or processing)
  useEffect(() => {
    if (!token || stage === 'loading' || stage === 'error') return;
    let cancelled = false;
    const poll = async () => {
      try {
        const s = await apiRequest<PublicSessionStatus>(`/public/sessions/${encodeURIComponent(token)}/status`);
        if (!cancelled) setStatusData(s);
      } catch {
        // transient poll error ignored
      }
    };
    poll();
    const id = window.setInterval(poll, 2500);
    return () => {
      cancelled = true;
      window.clearInterval(id);
    };
  }, [token, stage]);

  // Clean up microphone tracks on unmount
  useEffect(() => {
    return () => {
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, [stream]);

  // Countdown timer synced to current question limit
  const currentQuestion = session?.questions[qIndex];
  useEffect(() => {
    if (stage === 'interview' && currentQuestion) {
      setRemainingSec(currentQuestion.time_limit_sec);
      setRecordedBlob(null);
      setRetryNote('');
    }
  }, [stage, qIndex, currentQuestion?.id]);

  useEffect(() => {
    if (!recording) return;
    if (remainingSec <= 0) {
      recorderRef.current?.stop();
      setRecording(false);
      return;
    }
    const id = window.setTimeout(() => setRemainingSec((s) => s - 1), 1000);
    return () => window.clearTimeout(id);
  }, [recording, remainingSec]);

  const requestMicrophone = async () => {
    setError('');
    try {
      const s = await navigator.mediaDevices.getUserMedia({ audio: true });
      setStream(s);
      setMicReady(true);
    } catch {
      setError('Microphone permission denied or unavailable. Please enable mic access to continue.');
    }
  };

  const startInterview = async () => {
    try {
      await apiRequest(`/public/sessions/${encodeURIComponent(token)}/start`, { method: 'POST' });
    } catch {
      // proceed even if already started
    }
    setStage('interview');
  };

  const startRecording = async () => {
    setError('');
    setRecordedBlob(null);
    let activeStream = stream;
    if (!activeStream || activeStream.getTracks().every((t) => t.readyState === 'ended')) {
      try {
        activeStream = await navigator.mediaDevices.getUserMedia({ audio: true });
        setStream(activeStream);
        setMicReady(true);
      } catch {
        setError('Unable to access microphone.');
        return;
      }
    }

    chunksRef.current = [];
    const mimeType = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
      ? 'audio/webm;codecs=opus'
      : MediaRecorder.isTypeSupported('audio/webm')
        ? 'audio/webm'
        : '';
    const recorder = mimeType
      ? new MediaRecorder(activeStream, { mimeType })
      : new MediaRecorder(activeStream);

    recorder.ondataavailable = (ev) => {
      if (ev.data && ev.data.size > 0) chunksRef.current.push(ev.data);
    };
    recorder.onstop = () => {
      const blob = new Blob(chunksRef.current, { type: recorder.mimeType || 'audio/webm' });
      setRecordedBlob(blob);
    };
    recorderRef.current = recorder;
    recorder.start(500);
    setRecording(true);
  };

  const stopRecording = () => {
    if (recorderRef.current && recorderRef.current.state !== 'inactive') {
      recorderRef.current.stop();
    }
    setRecording(false);
  };

  const submitAnswer = async () => {
    if (!currentQuestion || !recordedBlob) return;
    setUploading(true);
    setError('');
    setRetryNote('');
    try {
      await uploadAudioWithRetry(token, currentQuestion.id, recordedBlob, 3, (attempt) => {
        setRetryNote(`Upload failed, retrying (${attempt}/3)...`);
      });
      const updated = new Set(submittedIds);
      updated.add(currentQuestion.id);
      setSubmittedIds(updated);
      setRecordedBlob(null);

      // Immediately move to next question while backend transcribes in background
      if (session && qIndex < session.questions.length - 1) {
        setQIndex(qIndex + 1);
      } else {
        await apiRequest(`/public/sessions/${encodeURIComponent(token)}/complete`, { method: 'POST' });
        stream?.getTracks().forEach((t) => t.stop());
        setStream(null);
        setStage('completed');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload failed after 3 attempts.');
    } finally {
      setUploading(false);
    }
  };

  const finishEarly = async () => {
    try {
      await apiRequest(`/public/sessions/${encodeURIComponent(token)}/complete`, { method: 'POST' });
      stream?.getTracks().forEach((t) => t.stop());
      setStream(null);
      setStage('completed');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to finalize interview.');
    }
  };

  const fmtTime = (sec: number) => {
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  };

  return (
    <Layout variant="candidate">
      {stage === 'loading' && (
        <div className="panel"><div className="panel-body mono text-sm">&gt; Initializing session...</div></div>
      )}

      {stage === 'error' && (
        <div className="panel">
          <div className="panel-header"><span>SESSION://ERROR</span></div>
          <div className="panel-body">
            <div className="alert alert-error">{error}</div>
          </div>
        </div>
      )}

      {stage === 'mic_check' && session && (
        <div className="panel" style={{ maxWidth: 780, margin: '1rem auto 0' }}>
          <div className="panel-header">
            <span>PREFLIGHT://MIC_CHECK</span>
            <StatusBadge value={session.status} />
          </div>
          <div className="panel-body">
            <h1 style={{ margin: '0 0 0.25rem', fontSize: '1.45rem' }}>{session.interview_title}</h1>
            <p className="text-muted text-sm">
              Candidate: <strong>{session.candidate_name}</strong> | Role: {session.role_name} |{' '}
              {session.questions.length} questions
            </p>

            <div className="alert alert-info mt-2">
              Your voice answers are transcribed asynchronously and <strong>audio files are deleted
              automatically after transcription</strong>. Evaluation focuses strictly on answer content;
              a human hiring manager makes the final decision.
            </div>

            <div className="mt-2">
              <div className="label">Live Microphone Signal Check</div>
              <WaveformCanvas stream={stream} active={micReady} />
            </div>

            {error && <div className="alert alert-error mt-2">{error}</div>}

            <div className="flex-row mt-2">
              <button type="button" className="btn btn-secondary" onClick={requestMicrophone}>
                {micReady ? 'Mic Active (Re-test)' : 'Enable & Test Microphone'}
              </button>
              <button type="button" className="btn" disabled={!micReady} onClick={startInterview}>
                &gt; Begin Interview
              </button>
            </div>
          </div>
        </div>
      )}

      {stage === 'interview' && session && currentQuestion && (
        <div style={{ maxWidth: 880, margin: '0 auto' }}>
          <div className="panel">
            <div className="panel-header">
              <span>
                QUESTION {qIndex + 1} / {session.questions.length} [{currentQuestion.question_type.toUpperCase()}]
              </span>
              <span className="mono" style={{ color: remainingSec <= 20 ? 'var(--error)' : 'var(--cyan)' }}>
                TIMER: {fmtTime(remainingSec)}
              </span>
            </div>
            <div className="panel-body">
              <div className="timer-track mb-2">
                <div
                  className={`timer-fill ${remainingSec <= 20 ? 'danger' : ''}`}
                  style={{ width: `${Math.max(0, (remainingSec / currentQuestion.time_limit_sec) * 100)}%` }}
                />
              </div>

              <h2 style={{ fontSize: '1.15rem', lineHeight: 1.5, margin: '0 0 1rem', fontFamily: 'var(--font-sans)' }}>
                {currentQuestion.prompt_text}
              </h2>

              <WaveformCanvas stream={stream} active={recording} />

              {error && <div className="alert alert-error mt-2">{error}</div>}
              {retryNote && <div className="alert alert-warn mt-2">{retryNote}</div>}

              <div className="flex-between mt-2">
                <div className="flex-row">
                  {!recording ? (
                    <button type="button" className="btn" onClick={startRecording} disabled={uploading}>
                      ● {recordedBlob ? 'Re-record Answer' : 'Start Recording'}
                    </button>
                  ) : (
                    <button type="button" className="btn btn-danger" onClick={stopRecording}>
                      ■ Stop Recording
                    </button>
                  )}

                  {recordedBlob && !recording && (
                    <button type="button" className="btn btn-secondary" onClick={submitAnswer} disabled={uploading}>
                      {uploading
                        ? 'Uploading...'
                        : qIndex < session.questions.length - 1
                          ? 'Submit & Next Question >'
                          : 'Submit & Finish Interview'}
                    </button>
                  )}
                </div>

                <div className="flex-row">
                  <span className="mono text-xs text-muted">
                    {submittedIds.size}/{session.questions.length} SUBMITTED
                  </span>
                  {submittedIds.size > 0 && !recording && (
                    <button type="button" className="btn btn-ghost btn-sm" onClick={finishEarly}>
                      Finish Now
                    </button>
                  )}
                </div>
              </div>
            </div>
          </div>

          <div className="panel mt-2">
            <div className="panel-header">
              <span>PIPELINE://LIVE_STATUS</span>
              <span className="text-xs text-muted">Async processing while you continue</span>
            </div>
            <div className="panel-body">
              <PipelineLog events={statusData?.pipeline_events || []} />
            </div>
          </div>
        </div>
      )}

      {stage === 'completed' && session && (
        <div className="panel" style={{ maxWidth: 820, margin: '1rem auto 0' }}>
          <div className="panel-header">
            <span>SESSION://SUBMITTED</span>
            <StatusBadge value={statusData?.status || session.status} />
          </div>
          <div className="panel-body">
            <h1 style={{ margin: '0 0 0.4rem', fontSize: '1.45rem', color: 'var(--accent)' }}>
              Interview Submitted
            </h1>
            <p className="text-muted text-sm">
              Thank you, {session.candidate_name}. Your responses are processing through our async
              evaluation pipeline. Temporary audio files are deleted immediately after transcription.
            </p>
            <div className="mt-2">
              <PipelineLog events={statusData?.pipeline_events || []} />
            </div>
            {statusData?.report_ready && (
              <div className="alert alert-info mt-2">
                Evaluation report generated and delivered to the hiring manager console.
              </div>
            )}
          </div>
        </div>
      )}
    </Layout>
  );
}
