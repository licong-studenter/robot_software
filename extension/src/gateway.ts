import { EventEmitter } from 'node:events';
import WebSocket from 'ws';

interface Pending {
  resolve: (value: unknown) => void;
  reject: (reason: Error) => void;
  timer: NodeJS.Timeout;
}

export class GatewayRpc extends EventEmitter {
  private socket: WebSocket | undefined;
  private pending = new Map<number, Pending>();
  private nextId = 1;
  private reconnectTimer: NodeJS.Timeout | undefined;
  private closed = false;

  constructor(private url: string) {
    super();
    this.connect();
  }

  private connect() {
    if (this.closed) return;
    try {
      this.socket = new WebSocket(this.url);
    } catch {
      this.scheduleReconnect();
      return;
    }
    this.socket.on('open', () => this.emit('status', 'connected'));
    this.socket.on('message', (raw) => {
      let payload: Record<string, unknown>;
      try {
        payload = JSON.parse(raw.toString());
      } catch {
        return;
      }
      if (payload.method === 'event') {
        const params = payload.params as { type: string; data: unknown };
        this.emit('event', params);
        return;
      }
      const id = Number(payload.id);
      const pending = this.pending.get(id);
      if (!pending) return;
      clearTimeout(pending.timer);
      this.pending.delete(id);
      if (payload.error) {
        pending.reject(new Error((payload.error as { message?: string }).message ?? 'Gateway request failed'));
      } else {
        pending.resolve(payload.result);
      }
    });
    this.socket.on('close', () => {
      this.emit('status', 'disconnected');
      for (const pending of this.pending.values()) {
        clearTimeout(pending.timer);
        pending.reject(new Error('Gateway disconnected'));
      }
      this.pending.clear();
      this.scheduleReconnect();
    });
    this.socket.on('error', () => this.socket?.close());
  }

  private scheduleReconnect() {
    if (this.closed || this.reconnectTimer) return;
    this.reconnectTimer = setTimeout(() => {
      this.reconnectTimer = undefined;
      this.connect();
    }, 2500);
  }

  request<T = unknown>(method: string, params: Record<string, unknown> = {}, timeout = 30000): Promise<T> {
    if (!this.socket || this.socket.readyState !== WebSocket.OPEN) {
      return Promise.reject(new Error('RobotStudio gateway is not connected'));
    }
    const id = this.nextId++;
    return new Promise<T>((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error(`Gateway timeout: ${method}`));
      }, timeout);
      this.pending.set(id, { resolve: resolve as (value: unknown) => void, reject, timer });
      this.socket!.send(JSON.stringify({ jsonrpc: '2.0', id, method, params }));
    });
  }

  close() {
    this.closed = true;
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer);
    this.socket?.close();
  }
}
