/**
 * Lossless PCM_16 WAV Recorder & Live PCM Chunk Streamer.
 * Explicitly disables browser AGC, noiseSuppression, and echoCancellation
 * so high-frequency fricatives, HNR, and spectral tilt remain uncorrupted.
 */

export function encodeWavPcm16(chunks: Float32Array[], sampleRate: number): Blob {
  const totalLen = chunks.reduce((acc, c) => acc + c.length, 0);
  const buffer = new ArrayBuffer(44 + totalLen * 2);
  const view = new DataView(buffer);

  const writeStr = (offset: number, s: string) => {
    for (let i = 0; i < s.length; i++) {
      view.setUint8(offset + i, s.charCodeAt(i));
    }
  };

  writeStr(0, "RIFF");
  view.setUint32(4, 36 + totalLen * 2, true);
  writeStr(8, "WAVE");
  writeStr(12, "fmt ");
  view.setUint32(16, 16, true); // PCM chunk size
  view.setUint16(20, 1, true); // PCM format
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeStr(36, "data");
  view.setUint32(40, totalLen * 2, true);

  let offset = 44;
  for (const chunk of chunks) {
    for (let i = 0; i < chunk.length; i++) {
      const s = Math.max(-1, Math.min(1, chunk[i]));
      view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true);
      offset += 2;
    }
  }
  return new Blob([buffer], { type: "audio/wav" });
}

export function concatFloat32WithGap(
  segments: Float32Array[][],
  sampleRate: number,
  gapSec = 0.4
): Blob {
  const gap = new Float32Array(Math.floor(sampleRate * gapSec));
  const merged: Float32Array[] = [];
  segments.forEach((seg, idx) => {
    merged.push(...seg);
    if (idx < segments.length - 1) merged.push(gap);
  });
  return encodeWavPcm16(merged, sampleRate);
}

export interface RawMicSession {
  sampleRate: number;
  stop: () => Promise<Float32Array[]>;
}

export async function startRawMicCapture(
  onChunk?: (pcm: Float32Array, rmsDb: number) => void,
  chunkSamples = 4096,
  recordChunks = true
): Promise<RawMicSession> {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: {
      channelCount: 1,
      echoCancellation: false,
      noiseSuppression: false,
      autoGainControl: false,
    },
  });

  const ctx = new AudioContext();
  const source = ctx.createMediaStreamSource(stream);
  const processor = ctx.createScriptProcessor(chunkSamples, 1, 1);
  const recorded: Float32Array[] = [];

  // Silent sink to keep ScriptProcessor active without speaker feedback
  const zeroGain = ctx.createGain();
  zeroGain.gain.value = 0;

  processor.onaudioprocess = (ev) => {
    const input = ev.inputBuffer.getChannelData(0);
    const copy = new Float32Array(input.length);
    copy.set(input);
    if (recordChunks) {
      recorded.push(copy);
    }

    if (onChunk) {
      let sumSq = 0;
      for (let i = 0; i < copy.length; i++) sumSq += copy[i] * copy[i];
      const rms = Math.sqrt(sumSq / copy.length + 1e-12);
      const rmsDb = 20 * Math.log10(rms + 1e-12);
      onChunk(copy, rmsDb);
    }
  };

  source.connect(processor);
  processor.connect(zeroGain);
  zeroGain.connect(ctx.destination);

  return {
    sampleRate: ctx.sampleRate,
    stop: async () => {
      processor.disconnect();
      source.disconnect();
      zeroGain.disconnect();
      stream.getTracks().forEach((t) => t.stop());
      await ctx.close();
      return recorded;
    },
  };
}
