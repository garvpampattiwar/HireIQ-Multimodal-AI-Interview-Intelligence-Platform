import { useEffect, useRef } from 'react';

interface WaveformCanvasProps {
  stream: MediaStream | null;
  active: boolean;
}

/**
 * Real-time microphone waveform visualization driven by Web Audio API AnalyserNode.
 * Draws a calm flat baseline when idle; respects prefers-reduced-motion.
 */
export function WaveformCanvas({ stream, active }: WaveformCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const drawBaseline = () => {
      const { width, height } = canvas;
      ctx.fillStyle = '#030608';
      ctx.fillRect(0, 0, width, height);
      ctx.strokeStyle = 'rgba(0, 255, 156, 0.35)';
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.moveTo(0, height / 2);
      ctx.lineTo(width, height / 2);
      ctx.stroke();
    };

    if (!stream || !active) {
      drawBaseline();
      return;
    }

    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const audioCtx = new AudioContext();
    const source = audioCtx.createMediaStreamSource(stream);
    const analyser = audioCtx.createAnalyser();
    analyser.fftSize = 1024;
    source.connect(analyser);

    const buffer = new Uint8Array(analyser.frequencyBinCount);
    let rafId = 0;
    let lastDraw = 0;

    const render = (ts: number) => {
      rafId = requestAnimationFrame(render);
      if (reducedMotion && ts - lastDraw < 250) return;
      lastDraw = ts;

      analyser.getByteTimeDomainData(buffer);
      const { width, height } = canvas;
      ctx.fillStyle = '#030608';
      ctx.fillRect(0, 0, width, height);

      ctx.lineWidth = 2;
      ctx.strokeStyle = '#00FF9C';
      ctx.beginPath();
      const slice = width / buffer.length;
      let x = 0;
      for (let i = 0; i < buffer.length; i++) {
        const v = buffer[i] / 128.0;
        const y = (v * height) / 2;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
        x += slice;
      }
      ctx.lineTo(width, height / 2);
      ctx.stroke();
    };

    rafId = requestAnimationFrame(render);
    return () => {
      cancelAnimationFrame(rafId);
      source.disconnect();
      audioCtx.close().catch(() => undefined);
    };
  }, [stream, active]);

  return (
    <canvas
      ref={canvasRef}
      width={680}
      height={92}
      className="waveform-canvas"
      aria-label={active ? 'Live microphone audio waveform' : 'Microphone waveform idle'}
    />
  );
}
