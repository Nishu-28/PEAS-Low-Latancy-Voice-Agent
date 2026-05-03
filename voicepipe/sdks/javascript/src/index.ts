/**
 * VoicePipe Client SDK
 *
 * Build voice AI agents with one API key. No AI/ML infrastructure needed.
 *
 * @example
 * ```typescript
 * import VoicePipe from 'voicepipe';
 *
 * const agent = VoicePipe({
 *   apiKey: 'vp_xxx',
 *   systemPrompt: 'You are a support agent for Acme Corp.',
 *   language: 'hi',
 * });
 *
 * agent.on('turn', (turn) => {
 *   console.log(`Latency: ${turn.latency.total_ms}ms`);
 * });
 *
 * agent.start();
 * ```
 */

// ── Types ──────────────────────────────────────────────────────────────────

export interface VoicePipeConfig {
  /** Your VoicePipe API key (vp_xxx). Get one at https://voicepipe.io/api-keys */
  apiKey: string;
  /** What the AI agent should do. */
  systemPrompt?: string;
  /** Language code: en, hi, ta, te, kn, ml, bn, gu, mr */
  language?: string;
  /** API server URL. Defaults to https://api.voicepipe.io */
  apiUrl?: string;
}

export interface TurnData {
  turn: number;
  user_text: string;
  agent_text: string;
  latency: {
    total_ms: number;
    llm_ttft_ms: number;
    tts_ttfb_ms: number;
    under_800ms: boolean;
  };
  cost: {
    stt_usd: number;
    llm_usd: number;
    tts_usd: number;
    total_usd: number;
  };
}

export interface TranscriptData {
  text: string;
  is_final: boolean;
}

export interface AgentTextData {
  text: string;
  is_complete: boolean;
}

export interface ErrorData {
  error: string;
  stage: string;
}

type EventMap = {
  ready: { session_id: string };
  transcript: TranscriptData;
  agent_text: AgentTextData;
  turn: TurnData;
  error: ErrorData;
  stopped: { turn_count: number };
};

type EventName = keyof EventMap;

// ── Client ─────────────────────────────────────────────────────────────────

export class VoicePipeClient {
  private config: Required<VoicePipeConfig>;
  private listeners: { [K in EventName]?: Array<(data: EventMap[K]) => void> } = {};
  private ws: WebSocket | null = null;
  private mediaStream: MediaStream | null = null;
  private audioContext: AudioContext | null = null;
  private turnCount = 0;
  private sessionId = '';
  private running = false;

  constructor(config: VoicePipeConfig) {
    if (!config.apiKey) {
      throw new Error('apiKey is required. Get one at https://voicepipe.io/api-keys');
    }
    this.config = {
      apiKey: config.apiKey,
      systemPrompt: config.systemPrompt || 'You are a helpful voice assistant.',
      language: config.language || 'en',
      apiUrl: (config.apiUrl || 'http://localhost:8080').replace(/\/$/, ''),
    };
  }

  /** Register an event listener. */
  on<K extends EventName>(event: K, callback: (data: EventMap[K]) => void): this {
    if (!this.listeners[event]) this.listeners[event] = [];
    (this.listeners[event] as Array<(data: EventMap[K]) => void>).push(callback);
    return this;
  }

  private emit<K extends EventName>(event: K, data: EventMap[K]) {
    const cbs = this.listeners[event];
    if (cbs) cbs.forEach((cb) => (cb as (data: EventMap[K]) => void)(data));
  }

  /** Start the voice agent. Requests mic permission and begins streaming. */
  async start(): Promise<void> {
    // 1. Create session
    const session = await this.createSession();
    this.sessionId = session.session_id;

    // 2. Get microphone
    this.mediaStream = await navigator.mediaDevices.getUserMedia({
      audio: {
        sampleRate: 16000,
        channelCount: 1,
        echoCancellation: true,
        noiseSuppression: true,
      },
    });

    // 3. Set up audio playback
    this.audioContext = new AudioContext({ sampleRate: 24000 });

    // 4. Connect WebSocket
    this.ws = new WebSocket(session.websocket_url);
    this.running = true;

    this.ws.onopen = () => {
      // Auth handshake
      this.ws!.send(JSON.stringify({
        api_key: this.config.apiKey,
        config: {
          system_prompt: this.config.systemPrompt,
          language: this.config.language,
        },
      }));
    };

    this.ws.onmessage = (event) => {
      const data = JSON.parse(event.data);
      this.handleMessage(data);
    };

    this.ws.onclose = () => {
      this.running = false;
      this.emit('stopped', { turn_count: this.turnCount });
    };

    this.ws.onerror = (err) => {
      this.emit('error', { error: 'WebSocket error', stage: 'connection' });
    };

    // 5. Start sending mic audio
    this.startMicCapture();
  }

  /** Stop the voice agent and clean up. */
  stop(): void {
    this.running = false;
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
    if (this.mediaStream) {
      this.mediaStream.getTracks().forEach((t) => t.stop());
      this.mediaStream = null;
    }
    if (this.audioContext) {
      this.audioContext.close();
      this.audioContext = null;
    }
  }

  /** Current session ID. */
  getSessionId(): string { return this.sessionId; }

  /** Number of completed turns. */
  getTurnCount(): number { return this.turnCount; }

  // ── Internal ─────────────────────────────────────────────────────

  private async createSession(): Promise<{ session_id: string; websocket_url: string }> {
    const resp = await fetch(`${this.config.apiUrl}/v1/sessions`, {
      method: 'POST',
      headers: {
        'X-API-Key': this.config.apiKey,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        system_prompt: this.config.systemPrompt,
        language: this.config.language,
      }),
    });

    if (resp.status === 401) throw new Error('Invalid API key');
    if (resp.status === 402) throw new Error('Usage limit reached. Upgrade your plan.');
    if (resp.status === 429) throw new Error('Too many concurrent sessions.');
    if (!resp.ok) throw new Error(`API error: ${resp.status} ${await resp.text()}`);

    return resp.json();
  }

  private startMicCapture(): void {
    if (!this.mediaStream || !this.ws) return;

    const audioCtx = new AudioContext({ sampleRate: 16000 });
    const source = audioCtx.createMediaStreamSource(this.mediaStream);
    const processor = audioCtx.createScriptProcessor(1024, 1, 1);

    processor.onaudioprocess = (e) => {
      if (!this.running || !this.ws || this.ws.readyState !== WebSocket.OPEN) return;

      const float32 = e.inputBuffer.getChannelData(0);
      // Convert Float32 to Int16 PCM
      const int16 = new Int16Array(float32.length);
      for (let i = 0; i < float32.length; i++) {
        const s = Math.max(-1, Math.min(1, float32[i]));
        int16[i] = s < 0 ? s * 0x8000 : s * 0x7FFF;
      }
      // Send as binary frame
      this.ws.send(int16.buffer);
    };

    source.connect(processor);
    processor.connect(audioCtx.destination);
  }

  private handleMessage(data: any): void {
    switch (data.type) {
      case 'session_started':
        this.emit('ready', { session_id: data.session_id });
        break;

      case 'transcript':
        this.emit('transcript', { text: data.text, is_final: data.is_final });
        break;

      case 'agent_text':
        this.emit('agent_text', { text: data.text, is_complete: data.is_complete });
        break;

      case 'agent_audio':
        this.playAudio(data.data, data.sample_rate || 24000);
        break;

      case 'turn_complete':
        this.turnCount++;
        this.emit('turn', data.turn);
        break;

      case 'error':
        this.emit('error', { error: data.error, stage: data.stage || '' });
        break;
    }
  }

  private playAudio(base64Data: string, sampleRate: number): void {
    if (!this.audioContext) return;

    const raw = atob(base64Data);
    const bytes = new Uint8Array(raw.length);
    for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);

    // Convert Int16 PCM to Float32 for Web Audio API
    const int16 = new Int16Array(bytes.buffer);
    const float32 = new Float32Array(int16.length);
    for (let i = 0; i < int16.length; i++) {
      float32[i] = int16[i] / 0x8000;
    }

    const buffer = this.audioContext.createBuffer(1, float32.length, sampleRate);
    buffer.getChannelData(0).set(float32);

    const source = this.audioContext.createBufferSource();
    source.buffer = buffer;
    source.connect(this.audioContext.destination);
    source.start();
  }
}

// ── Default export (convenience) ───────────────────────────────────────────

/**
 * Create a VoicePipe agent.
 *
 * @example
 * ```typescript
 * import VoicePipe from 'voicepipe';
 *
 * const agent = VoicePipe({
 *   apiKey: 'vp_xxx',
 *   systemPrompt: 'You are a support agent.',
 * });
 *
 * agent.on('turn', (t) => console.log(t.latency.total_ms));
 * agent.start();
 * ```
 */
export default function VoicePipe(config: VoicePipeConfig): VoicePipeClient {
  return new VoicePipeClient(config);
}
