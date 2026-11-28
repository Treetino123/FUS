/**
 * Collects 16 kHz mono 16-bit PCM frames from either:
 * 1) Even Realities G2 4-mic array (via bridge.audioControl + audioEvent.audioPcm), or
 * 2) Browser microphone fallback (navigator.mediaDevices.getUserMedia -> 16kHz PCM)
 * and encodes a standard WAV Blob for POST /api/v2/voice.
 */
export class G2AudioRecorder {
  private chunks: Uint8Array[] = [];
  private totalBytes = 0;
  private stream: MediaStream | null = null;
  private ctx: AudioContext | null = null;
  private proc: ScriptProcessorNode | null = null;

  reset(): void {
    this.chunks = [];
    this.totalBytes = 0;
  }

  pushPcm(chunk: Uint8Array): void {
    if (!chunk || chunk.length === 0) return;
    this.chunks.push(chunk);
    this.totalBytes += chunk.length;
  }

  async startBrowserMic(): Promise<boolean> {
    if (!navigator.mediaDevices?.getUserMedia) return false;
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      this.ctx = new AudioContext({ sampleRate: 16000 });
      const src = this.ctx.createMediaStreamSource(this.stream);
      this.proc = this.ctx.createScriptProcessor(4096, 1, 1);
      this.proc.onaudioprocess = (ev) => {
        const input = ev.inputBuffer.getChannelData(0);
        const pcm16 = new Int16Array(input.length);
        for (let i = 0; i < input.length; i++) {
          const s = Math.max(-1, Math.min(1, input[i]));
          pcm16[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
        }
        this.pushPcm(new Uint8Array(pcm16.buffer));
      };
      src.connect(this.proc);
      this.proc.connect(this.ctx.destination);
      return true;
    } catch {
      return false;
    }
  }

  async stopBrowserMic(): Promise<void> {
    if (this.proc) {
      this.proc.disconnect();
      this.proc = null;
    }
    if (this.ctx) {
      await this.ctx.close().catch(() => {});
      this.ctx = null;
    }
    if (this.stream) {
      this.stream.getTracks().forEach((t) => t.stop());
      this.stream = null;
    }
  }

  get byteLength(): number {
    return this.totalBytes;
  }

  toWavBlob(sampleRate = 16000): Blob {
    const pcm = new Uint8Array(this.totalBytes);
    let offset = 0;
    for (const c of this.chunks) {
      pcm.set(c, offset);
      offset += c.length;
    }

    const header = new ArrayBuffer(44);
    const view = new DataView(header);
    const writeStr = (pos: number, s: string) => {
      for (let i = 0; i < s.length; i++) view.setUint8(pos + i, s.charCodeAt(i));
    };

    writeStr(0, "RIFF");
    view.setUint32(4, 36 + pcm.length, true);
    writeStr(8, "WAVE");
    writeStr(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, sampleRate, true);
    view.setUint32(28, sampleRate * 2, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    writeStr(36, "data");
    view.setUint32(40, pcm.length, true);

    return new Blob([header, pcm], { type: "audio/wav" });
  }
}
