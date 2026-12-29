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
    <div className="space-y-4">
      {/* Mode Switch + Label Bar */}
      <div className="md-card flex flex-wrap items-center justify-between gap-3 p-3.5">
        <div className="inline-flex overflow-hidden rounded-md border border-[#383D47] bg-[#14161A] text-xs">
          <button
            onClick={() => setMode("guided")}
            className={`flex items-center gap-1.5 px-3.5 py-2 transition ${
              mode === "guided"
                ? "bg-[#303540] font-semibold text-[#F1F3F6]"
                : "text-[#9BA1AD] hover:bg-[#22252C]"
            }`}
          >
            <ClipboardList className="h-3.5 w-3.5" />
            90 秒标准体检 (5 步)
          </button>
          <button
            onClick={() => setMode("upload")}
            className={`flex items-center gap-1.5 border-l border-[#383D47] px-3.5 py-2 transition ${
              mode === "upload"
                ? "bg-[#303540] font-semibold text-[#F1F3F6]"
                : "text-[#9BA1AD] hover:bg-[#22252C]"
            }`}
          >
            <Upload className="h-3.5 w-3.5" />
            自由录制 / 导入音频
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          {referenceLabel && (
            <span className="rounded border border-[#474D59] bg-[#262930] px-2.5 py-1 text-xs text-[#E4E6EB]">
              参考目标：{referenceLabel}
            </span>
          )}
          <input
            type="text"
            value={sessionLabel}
            onChange={(e) => setSessionLabel(e.target.value)}
            placeholder="可选：为本次录音备注名称..."
            className="w-56 rounded-md border border-[#3A3F4A] bg-[#14161A] px-3 py-1.5 text-xs text-[#E4E6EB] placeholder-[#6F7685] focus:border-[#8E95A2] focus:outline-none"
          />
        </div>
      </div>

      {error && (
        <div className="rounded-md border border-[#543438] bg-[#291B1D] px-3.5 py-2.5 text-xs text-[#E6A3A3]">
          {error}
        </div>
      )}

      {mode === "guided" && protocol && activeStep && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          {/* Left: 5 Steps List */}
          <div className="space-y-2 lg:col-span-4">
            <div className="md-card-low p-3 text-xs text-[#9BA1AD]">
              <div className="font-semibold text-[#E4E6EB]">推荐采集环境</div>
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
                  className={`flex w-full items-center justify-between rounded-md border p-3 text-left transition ${
                    isSelected
                      ? "border-[#5D6472] bg-[#262930]"
                      : "border-[#2E323B] bg-[#181A1E] hover:border-[#3E434E]"
                  }`}
                >
                  <div>
                    <div className="font-mono text-[11px] text-[#9BA1AD]">
                      Step {step.order} · 约 {step.duration_sec}s
                    </div>
                    <div className="mt-0.5 text-sm font-medium text-[#E4E6EB]">{step.title}</div>
                  </div>
                  {clip ? (
                    <span className="flex items-center gap-1 font-mono text-xs text-[#8AC4A0]">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      {clip.durationSec.toFixed(1)}s
                    </span>
                  ) : (
                    <span className="text-xs text-[#6F7685]">未录</span>
                  )}
                </button>
              );
            })}

            <button
              disabled={recordedCount === 0 || analyzing || recordingKey !== null}
              onClick={() => submitGuidedAnalysis()}
              className="md-btn-filled flex w-full items-center justify-center gap-2 px-4 py-2.5 text-xs"
            >
              {analyzing ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  正在运行全维度声学评估...
                </>
              ) : (
                <>
                  <Sparkles className="h-4 w-4" />
                  合并已录 {recordedCount}/{protocol.steps.length} 步并生成报告
                </>
              )}
            </button>
          </div>

          {/* Right: Teleprompter & Recorder */}
          <div className="md-card flex flex-col justify-between p-5 lg:col-span-8">
            <div className="space-y-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="rounded border border-[#3E434E] bg-[#262930] px-2.5 py-0.5 font-mono text-xs font-medium text-[#E4E6EB]">
                  Step {activeStep.order} / {protocol.steps.length}
                </span>
                <span className="text-xs text-[#8E95A2]">
                  重点测项：{activeStep.primary_metrics.slice(0, 3).join(" · ")}
                </span>
              </div>

              <h3 className="text-lg font-semibold text-[#F1F3F6]">{activeStep.title}</h3>
              <p className="text-xs leading-relaxed text-[#B8BDC7]">{activeStep.instruction}</p>

              <div className="space-y-2 rounded-md border border-[#32363F] bg-[#14161A] p-4">
                {activeStep.prompts.map((p, i) => (
                  <p key={i} className="text-base leading-loose tracking-wide text-[#ECEFF4]">
                    {p}
                  </p>
                ))}
              </div>
            </div>

            <div className="mt-5 space-y-3.5 border-t border-[#2E323B] pt-4">
              {recordingKey === activeStep.id && (
                <div className="space-y-1.5">
                  <div className="flex justify-between font-mono text-xs text-[#D2D7E0]">
                    <span>● 正在无损 PCM 采集...</span>
                    <span>
                      {recElapsed.toFixed(1)}s / 建议 {activeStep.duration_sec}s
                    </span>
                  </div>
                  <div className="h-1.5 w-full overflow-hidden rounded bg-[#2B2F37]">
                    <div
                      className="h-full bg-[#8AC4A0] transition-all duration-75"
                      style={{ width: `${rmsPct}%` }}
                    />
                  </div>
                </div>
              )}

              <div className="flex flex-wrap items-center gap-2.5">
                {recordingKey === activeStep.id ? (
                  <button
                    onClick={() => stopRecording(activeStep.id)}
                    className="flex items-center gap-2 rounded-md border border-[#543438] bg-[#291B1D] px-4 py-2 text-xs font-semibold text-[#DF8B8B] hover:bg-[#362225]"
                  >
                    <Square className="h-3.5 w-3.5 fill-current" />
                    停止录制本步
                  </button>
                ) : (
                  <button
                    disabled={recordingKey !== null || analyzing}
                    onClick={() => startRecording(activeStep.id)}
                    className="md-btn-filled flex items-center gap-2 px-4 py-2 text-xs"
                  >
                    {clips[activeStep.id] ? (
                      <RotateCcw className="h-3.5 w-3.5" />
                    ) : (
                      <Mic className="h-3.5 w-3.5" />
                    )}
                    {clips[activeStep.id] ? "重录本步" : "开始录制本步"}
                  </button>
                )}

                {clips[activeStep.id] && recordingKey === null && (
                  <>
                    <audio controls src={clips[activeStep.id].previewUrl} className="h-8 max-w-[240px]" />
                    <button
                      disabled={analyzing}
                      onClick={() => submitGuidedAnalysis(activeStep.id)}
                      className="md-btn-tonal px-3 py-1.5 text-xs"
                    >
                      仅分析本步
                    </button>
                  </>
                )}

                {activeStepIdx < protocol.steps.length - 1 && (
                  <button
                    onClick={() => setActiveStepIdx((i) => i + 1)}
                    className="ml-auto rounded px-2.5 py-1 text-xs font-medium text-[#B8BDC7] hover:bg-[#262930] hover:text-white"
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
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {/* Quick Free Recorder */}
          <div className="md-card flex flex-col justify-between p-5">
            <div>
              <h3 className="text-sm font-semibold text-[#F1F3F6]">快速自由录音（无损 WAV）</h3>
              <p className="mt-1 text-xs text-[#9BA1AD]">
                适合日常随手录一段 15–30 秒口语或练习句子，立即评估音色与耐力漂移。
              </p>
            </div>

            <div className="my-5 space-y-3">
              {recordingKey === "free" && (
                <div className="space-y-1.5">
                  <div className="flex justify-between font-mono text-xs text-[#D2D7E0]">
                    <span>● 正在录制...</span>
                    <span>{recElapsed.toFixed(1)}s</span>
                  </div>
                  <div className="h-1.5 w-full overflow-hidden rounded bg-[#2B2F37]">
                    <div className="h-full bg-[#8AC4A0]" style={{ width: `${rmsPct}%` }} />
                  </div>
                </div>
              )}

              {clips.free && recordingKey !== "free" && (
                <audio controls src={clips.free.previewUrl} className="w-full" />
              )}
            </div>

            <div className="flex flex-wrap gap-2.5">
              {recordingKey === "free" ? (
                <button
                  onClick={() => stopRecording("free")}
                  className="flex items-center gap-2 rounded-md border border-[#543438] bg-[#291B1D] px-4 py-2 text-xs font-semibold text-[#DF8B8B]"
                >
                  <Square className="h-3.5 w-3.5 fill-current" />
                  停止录音
                </button>
              ) : (
                <button
                  disabled={recordingKey !== null || analyzing}
                  onClick={() => startRecording("free")}
                  className="md-btn-filled flex items-center gap-2 px-4 py-2 text-xs"
                >
                  <Mic className="h-3.5 w-3.5" />
                  {clips.free ? "重新录制" : "开始自由录音"}
                </button>
              )}

              {clips.free && recordingKey !== "free" && (
                <button
                  disabled={analyzing}
                  onClick={async () => {
                    const c = clips.free;
                    const wav = encodeWavPcm16(c.chunks, c.sampleRate);
                    await handleFileUpload(
                      new File([wav], `free_${Date.now()}.wav`, { type: "audio/wav" })
                    );
                  }}
                  className="md-btn-tonal flex items-center gap-2 px-4 py-2 text-xs"
                >
                  {analyzing ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Sparkles className="h-3.5 w-3.5" />
                  )}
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
            className="flex cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed border-[#494E59] bg-[#181A1E] p-8 text-center transition hover:border-[#8E95A2] hover:bg-[#1E2025]"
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
                <Loader2 className="h-8 w-8 animate-spin text-[#B8BDC7]" />
                <p className="mt-3 text-xs font-medium text-[#E4E6EB]">正在本机运行全维度声学引擎...</p>
              </>
            ) : (
              <>
                <FileAudio className="h-8 w-8 text-[#8E95A2]" />
                <p className="mt-3 text-sm font-medium text-[#E4E6EB]">
                  点击选择或拖拽本地录音文件到此处
                </p>
                <p className="mt-1 text-xs text-[#8E95A2]">
                  支持 WAV / FLAC / MP3 / M4A / OGG（推荐 44.1–48kHz 无损 WAV，100% 本机解析）
                </p>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
