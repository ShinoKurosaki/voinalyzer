import { useEffect, useRef, useState } from "react";
import { FileAudio, Loader2, Mic, RotateCcw, Square } from "lucide-react";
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
  const [sessionLabel, setSessionLabel] = useState("");
  const [analyzing, setAnalyzing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const micRef = useRef<RawMicSession | null>(null);
  const timerRef = useRef<number | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const previewUrlsRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    fetchProtocol().then(setProtocol).catch(() => {});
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
      const mic = await startRawMicCapture(() => {}, 4096);
      micRef.current = mic;
      setRecordingKey(key);
      setRecElapsed(0);
      const t0 = performance.now();
      timerRef.current = window.setInterval(() => {
        setRecElapsed((performance.now() - t0) / 1000);
      }, 100);
    } catch (e) {
      setError(e instanceof Error ? e.message : "麦克风启动失败");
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
      setError("录音过短");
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
      return { ...prev, [key]: { chunks, sampleRate: mic.sampleRate, durationSec: dur, previewUrl } };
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
        autoLabel = sessionLabel.trim() || stepObj?.title || singleStepId;
      } else {
        const ordered = protocol.steps.map((s) => clips[s.id]).filter((c): c is StepClip => Boolean(c));
        if (ordered.length === 0) throw new Error("请先录制");
        wavBlob = concatFloat32WithGap(ordered.map((c) => c.chunks), ordered[0].sampleRate, 0.45);
        filename = `mandarin_90s_${Date.now()}.wav`;
        autoLabel =
          sessionLabel.trim() ||
          `90秒体检 · ${new Date().toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit" })}`;
      }
      const detail = await analyzeAudioFile(wavBlob, filename, targetProfile, autoLabel, referenceSessionId);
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
      setError(e instanceof Error ? e.message : "分析失败");
    } finally {
      setAnalyzing(false);
    }
  };

  const recordedCount = protocol ? protocol.steps.filter((s) => Boolean(clips[s.id])).length : 0;
  const activeStep = protocol?.steps[activeStepIdx];

  return (
    <div className="space-y-5">
      {/* Top Mode Connected Switch + Optional Note */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex gap-[2px] text-[14px]">
          <button
            onClick={() => setMode("guided")}
            className={`px-4 py-2 font-semibold transition ${
              mode === "guided"
                ? "rounded-full bg-[#B3C6F9] text-[#1D2D52]"
                : "rounded-l-full rounded-r-[4px] bg-[#18191F] text-[#A9AAB5] hover:bg-[#23262E]"
            }`}
          >
            90秒体检
          </button>
          <button
            onClick={() => setMode("upload")}
            className={`px-4 py-2 font-semibold transition ${
              mode === "upload"
                ? "rounded-full bg-[#B3C6F9] text-[#1D2D52]"
                : "rounded-r-full rounded-l-[4px] bg-[#18191F] text-[#A9AAB5] hover:bg-[#23262E]"
            }`}
          >
            录音 / 导入
          </button>
        </div>

        <div className="flex items-center gap-2">
          {referenceLabel && <span className="fl-pill text-[#D9C0F2]">参考 · {referenceLabel}</span>}
          <input
            type="text"
            value={sessionLabel}
            onChange={(e) => setSessionLabel(e.target.value)}
            placeholder="备注名称"
            className="h-10 w-52 rounded-full bg-[#18191F] px-4 text-[14px] text-[#E4E5F0] placeholder-[#A9AAB5]/55 focus:bg-[#23262E] focus:outline-none"
          />
        </div>
      </div>

      {error && <p className="px-1 text-[13px] text-[#FFB4AB]">{error}</p>}

      {mode === "guided" && protocol && activeStep && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          {/* Segmented 5-step Ledger */}
          <div className="space-y-3 lg:col-span-4">
            <div className="fl-seg-list">
              {protocol.steps.map((step, idx) => {
                const clip = clips[step.id];
                const selected = idx === activeStepIdx;
                return (
                  <button
                    key={step.id}
                    onClick={() => setActiveStepIdx(idx)}
                    className={`fl-seg-row flex w-full items-center justify-between px-4 py-3.5 text-left ${
                      selected ? "!bg-[#23262E]" : ""
                    }`}
                  >
                    <span className={`text-[15px] font-medium ${selected ? "text-[#B3C6F9]" : "text-[#E4E5F0]"}`}>
                      {step.order}. {step.title}
                    </span>
                    <span className={`text-[13px] font-semibold ${clip ? "text-[#B3C6F9]" : "text-[#A9AAB5]/65"}`}>
                      {clip ? `✓ ${clip.durationSec.toFixed(1)}s` : `${step.duration_sec}s`}
                    </span>
                  </button>
                );
              })}
            </div>

            <button
              disabled={recordedCount === 0 || analyzing || recordingKey !== null}
              onClick={() => submitGuidedAnalysis()}
              className="fl-btn-primary flex h-12 w-full items-center justify-center gap-2 text-[15px]"
            >
              {analyzing ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  分析中
                </>
              ) : (
                `生成报告 (${recordedCount}/${protocol.steps.length})`
              )}
            </button>
          </div>

          {/* Clean Teleprompter Plate */}
          <div className="fl-hero flex flex-col justify-between p-6 lg:col-span-8">
            <div className="space-y-4">
              <div className="flex items-center justify-between">
                <h3 className="text-[20px] font-semibold text-[#E4E5F0]">{activeStep.title}</h3>
                <span className="text-[13px] font-semibold text-[#A9AAB5]">
                  {recordingKey === activeStep.id ? `${recElapsed.toFixed(1)}s` : `${activeStep.duration_sec}s`}
                </span>
              </div>

              <div className="space-y-2.5 rounded-[16px] bg-[#23262E] p-5">
                {activeStep.prompts.map((p, i) => (
                  <p key={i} className="text-[17px] leading-relaxed text-[#E4E5F0]">
                    {p}
                  </p>
                ))}
              </div>
            </div>

            <div className="mt-6 flex flex-wrap items-center gap-3">
              {recordingKey === activeStep.id ? (
                <button
                  onClick={() => stopRecording(activeStep.id)}
                  className="fl-btn-rose flex h-11 items-center gap-2 px-6 text-[15px]"
                >
                  <Square className="h-3.5 w-3.5 fill-current" />
                  停止
                </button>
              ) : (
                <button
                  disabled={recordingKey !== null || analyzing}
                  onClick={() => startRecording(activeStep.id)}
                  className="fl-btn-primary flex h-11 items-center gap-2 px-6 text-[15px]"
                >
                  {clips[activeStep.id] ? <RotateCcw className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
                  {clips[activeStep.id] ? "重录" : "录制"}
                </button>
              )}

              {clips[activeStep.id] && recordingKey === null && (
                <>
                  <audio controls src={clips[activeStep.id].previewUrl} className="h-9 max-w-[220px]" />
                  <button
                    disabled={analyzing}
                    onClick={() => submitGuidedAnalysis(activeStep.id)}
                    className="fl-btn-tonal h-11 px-4 text-[14px]"
                  >
                    单步分析
                  </button>
                </>
              )}

              {activeStepIdx < protocol.steps.length - 1 && (
                <button
                  onClick={() => setActiveStepIdx((i) => i + 1)}
                  className="ml-auto text-[14px] font-semibold text-[#B3C6F9]"
                >
                  下一步 →
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {mode === "upload" && (
        <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
          <div className="fl-hero flex flex-col justify-between p-6">
            <div className="flex items-center justify-between">
              <h3 className="text-[20px] font-semibold text-[#E4E5F0]">自由录音</h3>
              {recordingKey === "free" && (
                <span className="text-[14px] font-semibold text-[#D9C0F2]">{recElapsed.toFixed(1)}s</span>
              )}
            </div>

            <div className="my-6">
              {clips.free && recordingKey !== "free" && (
                <audio controls src={clips.free.previewUrl} className="w-full" />
              )}
            </div>

            <div className="flex gap-3">
              {recordingKey === "free" ? (
                <button
                  onClick={() => stopRecording("free")}
                  className="fl-btn-rose flex h-11 items-center gap-2 px-6 text-[15px]"
                >
                  <Square className="h-3.5 w-3.5 fill-current" />
                  停止
                </button>
              ) : (
                <button
                  disabled={recordingKey !== null || analyzing}
                  onClick={() => startRecording("free")}
                  className="fl-btn-primary flex h-11 items-center gap-2 px-6 text-[15px]"
                >
                  <Mic className="h-4 w-4" />
                  {clips.free ? "重录" : "开始录音"}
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
                  className="fl-btn-tonal h-11 px-5 text-[15px]"
                >
                  {analyzing ? "分析中" : "分析"}
                </button>
              )}
            </div>
          </div>

          <div
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              const f = e.dataTransfer.files?.[0];
              if (f) handleFileUpload(f);
            }}
            onClick={() => fileInputRef.current?.click()}
            className="fl-hero flex cursor-pointer flex-col items-center justify-center p-10 text-center transition hover:bg-[#1F2129]"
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
              <Loader2 className="h-7 w-7 animate-spin text-[#B3C6F9]" />
            ) : (
              <>
                <FileAudio className="h-7 w-7 text-[#A9AAB5]" />
                <p className="mt-3 text-[15px] font-semibold text-[#E4E5F0]">导入本地音频</p>
                <p className="mt-1 text-[13px] text-[#A9AAB5]">WAV · FLAC · MP3 · M4A</p>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
