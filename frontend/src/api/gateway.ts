export type GatewayStatus = 'connecting' | 'connected' | 'disconnected';

type Pending = {
  resolve: (value: unknown) => void;
  reject: (reason: Error) => void;
  timer: number;
};

type Listener = (event: { type: string; data: unknown }) => void;

export class GatewayClient {
  private socket: WebSocket | null = null;
  private pending = new Map<number, Pending>();
  private nextId = 1;
  private listeners = new Set<Listener>();
  private statusListeners = new Set<(status: GatewayStatus) => void>();
  private retryTimer: number | null = null;
  private closed = false;
  private url: string;

  constructor(url = 'ws://127.0.0.1:8765') {
    this.url = url;
  }

  getStatus() {
    return this.socket?.readyState === WebSocket.OPEN ? 'connected' : 'disconnected';
  }

  connect() {
    if (this.closed) return;
    this.setStatus('connecting');
    try {
      this.socket = new WebSocket(this.url);
    } catch {
      this.scheduleReconnect();
      return;
    }
    this.socket.onopen = () => {
      this.setStatus('connected');
    };
    this.socket.onmessage = (message) => {
      let payload: Record<string, unknown>;
      try {
        payload = JSON.parse(String(message.data));
      } catch {
        return;
      }
      if (payload.method === 'event') {
        this.listeners.forEach((listener) => listener(payload.params as { type: string; data: unknown }));
        return;
      }
      const id = Number(payload.id);
      const pending = this.pending.get(id);
      if (!pending) return;
      window.clearTimeout(pending.timer);
      this.pending.delete(id);
      if (payload.error) {
        const error = payload.error as { message?: string };
        pending.reject(new Error(error.message ?? 'Gateway request failed'));
      } else {
        pending.resolve(payload.result);
      }
    };
    this.socket.onclose = () => {
      this.setStatus('disconnected');
      this.pending.forEach((pending) => {
        window.clearTimeout(pending.timer);
        pending.reject(new Error('Gateway disconnected'));
      });
      this.pending.clear();
      this.scheduleReconnect();
    };
    this.socket.onerror = () => {
      this.socket?.close();
    };
  }

  private scheduleReconnect() {
    if (this.closed || this.retryTimer !== null) return;
    this.retryTimer = window.setTimeout(() => {
      this.retryTimer = null;
      this.connect();
    }, 2500);
  }

  private setStatus(status: GatewayStatus) {
    this.statusListeners.forEach((listener) => listener(status));
  }

  request<T = unknown>(method: string, params: Record<string, unknown> | unknown[] = {}, timeout = 30000): Promise<T> {
    if (!this.socket || this.socket.readyState !== WebSocket.OPEN) {
      return Promise.reject(new Error('RobotStudio gateway is not connected'));
    }
    const id = this.nextId++;
    return new Promise<T>((resolve, reject) => {
      const timer = window.setTimeout(() => {
        this.pending.delete(id);
        reject(new Error(`Gateway timeout: ${method}`));
      }, timeout);
      this.pending.set(id, {
        resolve: resolve as (value: unknown) => void,
        reject,
        timer,
      });
      this.socket!.send(JSON.stringify({ jsonrpc: '2.0', id, method, params }));
    });
  }

  onEvent(listener: Listener) {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  onStatus(listener: (status: GatewayStatus) => void) {
    this.statusListeners.add(listener);
    return () => this.statusListeners.delete(listener);
  }

  close() {
    this.closed = true;
    if (this.retryTimer !== null) window.clearTimeout(this.retryTimer);
    this.socket?.close();
  }
}

export const gateway = new GatewayClient(
  (import.meta as ImportMeta & { env?: Record<string, string> }).env?.VITE_GATEWAY_URL ?? 'ws://127.0.0.1:8765',
);
