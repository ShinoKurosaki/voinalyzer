import { useEffect, useRef, useState } from "react";
import {
  CheckCircle2,
  ClipboardList,
  FileAudio,
  Loader2,
  Mic,
  RotateCcw,
  Sparkles,
  Square,
  Upload,
} from "lucide-react";
import { analyzeAudioFile, fetchProtocol } from "../api";
import type { ProtocolSpec, SessionDetail, TargetProfile } from "../types";
import {
  concatFloat32WithGap,
  encodeWavPcm16,
  startRawMicCapture,
  type RawMicSession,
} from "../utils/wavRecorder";

interface Props {
  targetProfile: TargetProfile;
  referenceSessionId: string | null;
  referenceLabel: string | null;
  onAnalysisComplete: (detail: SessionDetail) => void;
}

interface StepClip {
  chunks: Float32Array[];
  sampleRate: number;
  durationSec: number;
  previewUrl: string;
}

export default function AssessmentPage({
  targetProfile,
  referenceSessionId,
  referenceLabel,
  onAnalysisComplete,
}: Props) {
  const [mode, setMode] = useState<"guided" | "upload">("guided");
  const [protocol, setProtocol] = useState<ProtocolSpec | null>(null);
  const [activeStepIdx, setActiveStepIdx] = useState(0);
  const [clips, setClips] = useState<Record<string, StepClip>>({});
  const [recordingKey, setRecordingKey] = useState<string | null>(null);
  const [recElapsed, setRecElapsed] = useState(0);
  const [liveRmsDb, setLiveRmsDb] = useState(-60);
  const [sessionLabel, setSessionLabel] = useState("");
  const [analyzing, setAnalyzing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const micRef = useRef<RawMicSession | null>(null);
  const timerRef = useRef<number | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const previewUrlsRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    fetchProtocol()
      .then(setProtocol)
      .catch(() => {});
    return () => {
      if (timerRef.current) window.clearInterval(timerRef.current);
      if (micRef.current) micRef.current.stop().catch(() => {});
      previewUrlsRef.current.forEach((u) => URL.revokeObjectURL(u));
      previewUrlsRef.current.clear();
    };
  }, []);

  const startRecording = async (key: string) => {
    setError(null);
    try {
      const mic = await startRawMicCapture((_pcm, rmsDb) => {
        setLiveRmsDb(rmsDb);
      }, 4096);
      micRef.current = mic;
      setRecordingKey(key);
      setRecElapsed(0);
      const t0 = performance.now();
      timerRef.current = window.setInterval(() => {
        setRecElapsed((performance.now() - t0) / 1000);
      }, 100);
    } catch (e) {
      setError(e instanceof Error ? `无法开启麦克风：${e.message}` : "麦克风启动失败");
    }
  };

  const stopRecording = async (key: string) => {
    if (timerRef.current) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
    const mic = micRef.current;
    micRef.current = null;
    setRecordingKey(null);
    if (!mic) return;
    const chunks = await mic.stop();
    const totalSamples = chunks.reduce((a, c) => a + c.length, 0);
    const dur = totalSamples / mic.sampleRate;
    if (dur < 0.35) {
      setError(`录音时长过短（仅 ${dur.toFixed(2)} 秒），请至少录制 1 秒以上人声。`);
      return;
    }
    const wav = encodeWavPcm16(chunks, mic.sampleRate);
    const previewUrl = URL.createObjectURL(wav);
    previewUrlsRef.current.add(previewUrl);

    setClips((prev) => {
      if (prev[key]?.previewUrl) {
        URL.revokeObjectURL(prev[key].previewUrl);
        previewUrlsRef.current.delete(prev[key].previewUrl);
      }
      return {
        ...prev,
        [key]: { chunks, sampleRate: mic.sampleRate, durationSec: dur, previewUrl },
      };
    });
  };

  const submitGuidedAnalysis = async (singleStepId?: string) => {
    if (!protocol) return;
    setError(null);
    setAnalyzing(true);
    try {
      let wavBlob: Blob;
      let filename: string;
      let autoLabel: string;

      if (singleStepId && clips[singleStepId]) {
        const c = clips[singleStepId];
        wavBlob = encodeWavPcm16(c.chunks, c.sampleRate);
        filename = `${singleStepId}.wav`;
        const stepObj = protocol.steps.find((s) => s.id === singleStepId);
        autoLabel = sessionLabel.trim() || `单步体检 · ${stepObj?.title ?? singleStepId}`;
      } else {
        const ordered = protocol.steps
          .map((s) => clips[s.id])
          .filter((c): c is StepClip => Boolean(c));
        if (ordered.length === 0) {
          throw new Error("请至少先录制 1 个步骤后再开始分析。");
        }
        const sr = ordered[0].sampleRate;
        wavBlob = concatFloat32WithGap(
          ordered.map((c) => c.chunks),
          sr,
          0.45
        );
        filename = `mandarin_90s_${Date.now()}.wav`;
        autoLabel =
          sessionLabel.trim() ||
          `90秒体检 (${ordered.length}/${protocol.steps.length}步 · ${new Date().toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" })})`;
      }

      const detail = await analyzeAudioFile(
        wavBlob,
        filename,
        targetProfile,
        autoLabel,
        referenceSessionId
      );
      onAnalysisComplete(detail);
    } catch (e) {
      setError(e instanceof Error ? e.message : "分析失败");
    } finally {
      setAnalyzing(false);
    }
  };

  const handleFileUpload = async (file: File) => {
    setError(null);
    setAnalyzing(true);
    try {
      const detail = await analyzeAudioFile(
        file,
        file.name,
        targetProfile,
        sessionLabel.trim() || file.name.replace(/\.[^.]+$/, ""),
        referenceSessionId
      );
      onAnalysisComplete(detail);
    } catch (e) {
      setError(e instanceof Error ? e.message : "上传分析失败");
    } finally {
      setAnalyzing(false);
    }
  };

  const recordedCount = protocol ? protocol.steps.filter((s) => Boolean(clips[s.id])).length : 0;
  const activeStep = protocol?.steps[activeStepIdx];
  const rmsPct = Math.max(0, Math.min(100, ((liveRmsDb + 60) / 55) * 100));

  return (
    <div className="space-y-5">
      {/* Mode Switch + Label Bar */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-800 bg-slate-900/70 p-4">
        <div className="flex gap-2">
          <button
            onClick={() => setMode("guided")}
            className={`flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-medium transition ${
              mode === "guided"
                ? "bg-cyan-500 text-slate-950"
                : "bg-slate-800/80 text-slate-300 hover:bg-slate-800"
            }`}
          >
            <ClipboardList className="h-4 w-4" />
            90 秒标准体检室 (5 步)
          </button>
          <button
            onClick={() => setMode("upload")}
            className={`flex items-center gap-2 rounded-xl px-4 py-2 text-sm font-medium transition ${
              mode === "upload"
                ? "bg-cyan-500 text-slate-950"
                : "bg-slate-800/80 text-slate-300 hover:bg-slate-800"
            }`}
          >
            <Upload className="h-4 w-4" />
            自由录制 / 导入本地录音
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {referenceLabel && (
            <span className="rounded-lg border border-fuchsia-500/40 bg-fuchsia-950/40 px-2.5 py-1 text-xs text-fuchsia-200">
              自定义参考目标：{referenceLabel}
            </span>
          )}
          <input
            type="text"
            value={sessionLabel}
            onChange={(e) => setSessionLabel(e.target.value)}
            placeholder="可选：为本次录音备注名称..."
            className="w-56 rounded-xl border border-slate-700 bg-slate-950 px-3 py-1.5 text-sm text-slate-200 placeholder-slate-500 focus:border-cyan-500 focus:outline-none"
          />
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-950/40 px-4 py-3 text-sm text-rose-200">
          {error}
        </div>
      )}

      {mode === "guided" && protocol && activeStep && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          {/* Left: 5 Steps Selector */}
          <div className="space-y-2.5 lg:col-span-4">
            <div className="rounded-xl border border-slate-800 bg-slate-900/50 p-3.5 text-xs text-slate-400">
              <div className="font-medium text-slate-200">推荐采集环境</div>
              <p className="mt-1 leading-relaxed">
                麦距 {protocol.recommended_setup.mic_distance_cm} cm · {protocol.recommended_setup.environment}
              </p>
            </div>

            {protocol.steps.map((step, idx) => {
              const clip = clips[step.id];
              const isSelected = idx === activeStepIdx;
              return (
                <button
                  key={step.id}
                  onClick={() => setActiveStepIdx(idx)}
                  className={`flex w-full items-center justify-between rounded-xl border p-3.5 text-left transition ${
                    isSelected
                      ? "border-cyan-500/70 bg-cyan-950/30"
                      : "border-slate-800 bg-slate-900/50 hover:border-slate-700"
                  }`}
                >
                  <div>
                    <div className="text-xs font-semibold text-cyan-400">
                      Step {step.order} · 约 {step.duration_sec}s
                    </div>
                    <div className="mt-0.5 text-sm font-medium text-slate-100">{step.title}</div>
                  </div>
                  {clip ? (
                    <span className="flex items-center gap-1 text-xs text-emerald-400">
                      <CheckCircle2 className="h-4 w-4" />
                      {clip.durationSec.toFixed(1)}s
                    </span>
                  ) : (
                    <span className="text-xs text-slate-500">未录</span>
                  )}
                </button>
              );
            })}

            <button
              disabled={recordedCount === 0 || analyzing || recordingKey !== null}
              onClick={() => submitGuidedAnalysis()}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-cyan-500 to-fuchsia-500 px-4 py-3 text-sm font-bold text-slate-950 transition hover:opacity-95 disabled:cursor-not-allowed disabled:opacity-40"
            >
              {analyzing ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  正在运行全维度声学评估...
                </>
              ) : (
                <>
                  <Sparkles className="h-4 w-4" />
                  合并已录 {recordedCount}/{protocol.steps.length} 步并生成全景报告
                </>
              )}
            </button>
          </div>

          {/* Right: Active Step Teleprompter & Lossless Recorder */}
          <div className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-slate-900/60 p-6 lg:col-span-8">
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <span className="rounded-full bg-cyan-500/15 px-3 py-1 text-xs font-semibold text-cyan-300">
                  Step {activeStep.order} / {protocol.steps.length}
                </span>
                <span className="text-xs text-slate-400">
                  重点测项：{activeStep.primary_metrics.slice(0, 3).join(" · ")}
                </span>
              </div>

              <h3 className="text-xl font-bold text-white">{activeStep.title}</h3>
              <p className="text-sm leading-relaxed text-slate-300">{activeStep.instruction}</p>

              {/* Teleprompter box */}
              <div className="space-y-2.5 rounded-2xl border border-slate-700/80 bg-slate-950/90 p-5">
                {activeStep.prompts.map((p, i) => (
                  <p key={i} className="text-base leading-loose tracking-wide text-amber-100">
                    {p}
                  </p>
                ))}
              </div>
            </div>

            {/* Controls */}
            <div className="mt-6 space-y-4 border-t border-slate-800 pt-5">
              {recordingKey === activeStep.id && (
                <div className="space-y-1.5">
                  <div className="flex justify-between font-mono text-xs text-cyan-300">
                    <span>● 正在无损 PCM 采集...</span>
                    <span>
                      {recElapsed.toFixed(1)}s / 建议 {activeStep.duration_sec}s
                    </span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
                    <div
                      className="h-full bg-cyan-400 transition-all duration-75"
                      style={{ width: `${rmsPct}%` }}
                    />
                  </div>
                </div>
              )}

              <div className="flex flex-wrap items-center gap-3">
                {recordingKey === activeStep.id ? (
                  <button
                    onClick={() => stopRecording(activeStep.id)}
                    className="flex items-center gap-2 rounded-xl bg-rose-500 px-5 py-2.5 text-sm font-semibold text-white hover:bg-rose-400"
                  >
                    <Square className="h-4 w-4 fill-current" />
                    停止录制本步
                  </button>
                ) : (
                  <button
                    disabled={recordingKey !== null || analyzing}
                    onClick={() => startRecording(activeStep.id)}
                    className="flex items-center gap-2 rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-40"
                  >
                    {clips[activeStep.id] ? (
                      <RotateCcw className="h-4 w-4" />
                    ) : (
                      <Mic className="h-4 w-4" />
                    )}
                    {clips[activeStep.id] ? "重录本步" : "开始录制本步"}
                  </button>
                )}

                {clips[activeStep.id] && recordingKey === null && (
                  <>
                    <audio controls src={clips[activeStep.id].previewUrl} className="h-9 max-w-[260px]" />
                    <button
                      disabled={analyzing}
                      onClick={() => submitGuidedAnalysis(activeStep.id)}
                      className="rounded-xl border border-slate-700 bg-slate-800 px-3.5 py-2 text-xs font-medium text-slate-200 hover:border-cyan-500/60"
                    >
                      仅分析本步
                    </button>
                  </>
                )}

                {activeStepIdx < protocol.steps.length - 1 && (
                  <button
                    onClick={() => setActiveStepIdx((i) => i + 1)}
                    className="ml-auto text-xs font-medium text-cyan-400 hover:text-cyan-300"
                  >
                    下一步 →
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>
      )}

      {mode === "upload" && (
        <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
          {/* Quick Free Recorder */}
          <div className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-slate-900/60 p-6">
            <div>
              <h3 className="text-base font-semibold text-white">快速自由录音（无损 WAV）</h3>
              <p className="mt-1 text-xs text-slate-400">
                适合日常随手录一段 15–30 秒口语或练习句子，立即评估音色与耐力漂移。
              </p>
            </div>

            <div className="my-6 space-y-3">
              {recordingKey === "free" && (
                <div className="space-y-1.5">
                  <div className="flex justify-between font-mono text-xs text-cyan-300">
                    <span>● 正在录制...</span>
                    <span>{recElapsed.toFixed(1)}s</span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
                    <div className="h-full bg-cyan-400" style={{ width: `${rmsPct}%` }} />
                  </div>
                </div>
              )}

              {clips.free && recordingKey !== "free" && (
                <audio controls src={clips.free.previewUrl} className="w-full" />
              )}
            </div>

            <div className="flex gap-3">
              {recordingKey === "free" ? (
                <button
                  onClick={() => stopRecording("free")}
                  className="flex items-center gap-2 rounded-xl bg-rose-500 px-4 py-2.5 text-sm font-semibold text-white"
                >
                  <Square className="h-4 w-4 fill-current" />
                  停止录音
                </button>
              ) : (
                <button
                  disabled={recordingKey !== null || analyzing}
                  onClick={() => startRecording("free")}
                  className="flex items-center gap-2 rounded-xl bg-cyan-500 px-4 py-2.5 text-sm font-semibold text-slate-950"
                >
                  <Mic className="h-4 w-4" />
                  {clips.free ? "重新录制" : "开始自由录音"}
                </button>
              )}

              {clips.free && recordingKey !== "free" && (
                <button
                  disabled={analyzing}
                  onClick={async () => {
                    const c = clips.free;
                    const wav = encodeWavPcm16(c.chunks, c.sampleRate);
                    await handleFileUpload(new File([wav], `free_${Date.now()}.wav`, { type: "audio/wav" }));
                  }}
                  className="flex items-center gap-2 rounded-xl bg-fuchsia-500 px-4 py-2.5 text-sm font-semibold text-slate-950"
                >
                  {analyzing ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
                  立即深度分析
                </button>
              )}
            </div>
          </div>

          {/* Local File Dropzone */}
          <div
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              const f = e.dataTransfer.files?.[0];
              if (f) handleFileUpload(f);
            }}
            onClick={() => fileInputRef.current?.click()}
            className="flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed border-slate-700 bg-slate-900/40 p-8 text-center transition hover:border-cyan-500/60 hover:bg-slate-900/70"
          >
            <input
              ref={fileInputRef}
              type="file"
              accept="audio/*,.wav,.mp3,.m4a,.flac,.ogg,.webm"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                e.target.value = "";
                if (f) handleFileUpload(f);
              }}
            />
            {analyzing ? (
              <>
                <Loader2 className="h-10 w-10 animate-spin text-cyan-400" />
                <p className="mt-3 text-sm font-medium text-cyan-200">正在本机运行全维度声学引擎...</p>
              </>
            ) : (
              <>
                <FileAudio className="h-10 w-10 text-slate-400" />
                <p className="mt-3 text-sm font-semibold text-slate-100">
                  点击选择或拖拽本地录音文件到此处
                </p>
                <p className="mt-1 text-xs text-slate-400">
                  支持 WAV / FLAC / MP3 / M4A / OGG（推荐 44.1–48kHz 无损 WAV，100% 本地解析不上传）
                </p>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
