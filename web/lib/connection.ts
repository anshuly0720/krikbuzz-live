/**
 * Keeps one WebSocket to the live feed open, whatever the network does.
 *
 * After a lost connection it reconnects with the number of the last ball it has. The server
 * first sends the balls that were missed, then "hello", then live ones, so nothing is lost.
 * There is no browser or React code here: hooks/useLiveMatch.ts connects the two.
 */
import type { Ball, ServerMessage } from "@/lib/types";

/** "slow": the live connection doesn't work, so we ask for new balls with normal requests. */
export type Status = "connecting" | "live" | "reconnecting" | "slow" | "offline";

/** The few parts of a WebSocket that we use, so tests can pass in a fake one. */
export type Socket = {
  onmessage: ((event: { data: string }) => void) | null;
  onclose: ((event: { code: number }) => void) | null;
  close(): void;
};

export type Options = {
  open: (since: number) => Socket;
  lastSeq: () => number;
  onBalls: (balls: Ball[]) => void;
  onMessage: (message: Exclude<ServerMessage, Ball>) => void;
  onStatus: (status: Status) => void;
  onStillFailing: () => void; // called after every failed try, from the third one on
};

const FIRST_DELAY = 500;
const LONGEST_DELAY = 10_000;
// The server sends something at least every 5 seconds, so 12 quiet seconds mean that the
// connection is dead, even if the browser hasn't noticed
const SILENCE = 12_000;
const PATIENCE = 3; // failed tries that a normal network hiccup may take

/**
 * How long to wait before the next try: up to twice as long each time. The random part keeps
 * thousands of fans from all coming back at the same moment after a server restart.
 */
export function retryDelay(attempt: number, random = Math.random()): number {
  return random * Math.min(LONGEST_DELAY, FIRST_DELAY * 2 ** attempt);
}

export class LiveConnection {
  private socket: Socket | null = null;
  private missed: Ball[] | null = null; // balls that arrive before "hello"
  private attempt = 0;
  private retryTimer: ReturnType<typeof setTimeout> | undefined;
  private silenceTimer: ReturnType<typeof setTimeout> | undefined;
  private lastSignOfLife = 0;

  constructor(private readonly options: Options) {}

  connect(): void {
    this.drop();
    const socket = this.options.open(this.options.lastSeq());
    this.socket = socket;
    this.missed = [];
    socket.onmessage = (event) => this.receive(JSON.parse(event.data));
    socket.onclose = () => this.retry();
    this.watchForSilence();
  }

  /** The device lost its network: wait for wake() instead of trying in vain. */
  goOffline(): void {
    this.drop();
    this.options.onStatus("offline");
  }

  /** The network is back or the page is visible again: don't wait for a timer. */
  wake(): void {
    const healthy = this.socket !== null && Date.now() - this.lastSignOfLife < SILENCE;
    if (healthy) return;
    this.attempt = 0;
    this.options.onStatus("reconnecting");
    this.connect();
  }

  stop(): void {
    this.drop();
  }

  private receive(message: ServerMessage): void {
    this.watchForSilence();
    if (message.type === "ball") {
      // Collect the missed balls and hand them over together: one screen update, not 100
      if (this.missed) this.missed.push(message);
      else this.options.onBalls([message]);
      return;
    }
    if (message.type === "hello") {
      if (this.missed?.length) this.options.onBalls(this.missed);
      this.missed = null;
      this.attempt = 0;
      this.options.onStatus("live");
    }
    this.options.onMessage(message);
  }

  private retry(): void {
    this.drop();
    this.options.onStatus("reconnecting");
    this.retryTimer = setTimeout(() => this.connect(), retryDelay(this.attempt++));
    if (this.attempt >= PATIENCE) this.options.onStillFailing();
  }

  private watchForSilence(): void {
    this.lastSignOfLife = Date.now();
    clearTimeout(this.silenceTimer);
    this.silenceTimer = setTimeout(() => this.retry(), SILENCE);
  }

  private drop(): void {
    clearTimeout(this.retryTimer);
    clearTimeout(this.silenceTimer);
    if (!this.socket) return;
    this.socket.onmessage = null;
    this.socket.onclose = null; // we are closing it ourselves
    this.socket.close();
    this.socket = null;
  }
}
