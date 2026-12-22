import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { LiveConnection, retryDelay, type Socket, type Status } from "@/lib/connection";
import type { Ball } from "@/lib/types";

/** A fake server: remembers every connection and what the page asked for. */
class FakeServer {
  sockets: (Socket & { since: number; closed: boolean })[] = [];
  received: number[] = [];
  updates = 0;
  statuses: Status[] = [];
  normalRequests = 0;

  connection = new LiveConnection({
    open: (since) => {
      const socket = { since, closed: false, onmessage: null, onclose: null, close() { this.closed = true; } };
      this.sockets.push(socket);
      return socket;
    },
    lastSeq: () => this.received.at(-1) ?? 0,
    onBalls: (balls) => {
      this.updates += 1;
      this.received.push(...balls.map((b) => b.seq));
    },
    onMessage: () => {},
    onStatus: (status) => this.statuses.push(status),
    onStillFailing: () => (this.normalRequests += 1),
  });

  get socket() {
    return this.sockets.at(-1)!;
  }

  send(message: object) {
    this.socket.onmessage?.({ data: JSON.stringify(message) });
  }

  ball(seq: number) {
    this.send({ type: "ball", seq } as Partial<Ball>);
  }
}

let server: FakeServer;

beforeEach(() => {
  vi.useFakeTimers();
  vi.spyOn(Math, "random").mockReturnValue(1); // always the longest wait
  server = new FakeServer();
  server.connection.connect();
});

afterEach(() => {
  server.connection.stop();
  vi.restoreAllMocks();
  vi.useRealTimers();
});

describe("a lost connection", () => {
  it("is replaced by one that asks for the balls after the last one we have", () => {
    server.send({ type: "hello" });
    server.ball(1);
    server.ball(2);
    server.socket.onclose?.({ code: 1012 });
    expect(server.statuses).toEqual(["live", "reconnecting"]);

    vi.advanceTimersByTime(500);
    expect(server.sockets).toHaveLength(2);
    expect(server.socket.since).toBe(2);

    server.updates = 0;
    [3, 4, 5].forEach((seq) => server.ball(seq));
    expect(server.updates).toBe(0); // missed balls are collected first...
    server.send({ type: "hello" });
    expect(server.updates).toBe(1); // ...and shown in one go
    server.ball(6);
    expect(server.received).toEqual([1, 2, 3, 4, 5, 6]);
    expect(server.statuses.at(-1)).toBe("live");
  });

  it("is noticed when the server falls silent, even if the browser says nothing", () => {
    server.send({ type: "hello" });
    vi.advanceTimersByTime(11_000);
    server.send({ type: "viewers", count: 1 });
    vi.advanceTimersByTime(11_000);
    expect(server.sockets).toHaveLength(1);
    vi.advanceTimersByTime(1_500);
    expect(server.sockets[0].closed).toBe(true);
    expect(server.sockets).toHaveLength(2);
  });
});

describe("retrying", () => {
  it("waits longer each time, but never more than 10 seconds", () => {
    expect([0, 1, 2, 3, 4, 5, 20].map((n) => retryDelay(n, 1))).toEqual([
      500, 1000, 2000, 4000, 8000, 10_000, 10_000,
    ]);
    expect(retryDelay(3, 0.25)).toBe(1000);
  });

  it("starts again with short waits after a success", () => {
    for (let i = 0; i < 4; i++) {
      server.socket.onclose?.({ code: 1006 });
      vi.advanceTimersByTime(10_000);
    }
    expect(server.sockets).toHaveLength(5);
    server.send({ type: "hello" });
    server.socket.onclose?.({ code: 1006 });
    vi.advanceTimersByTime(500);
    expect(server.sockets).toHaveLength(6);
  });
});

describe("a network that blocks WebSockets", () => {
  it("is handled with normal requests, but a short hiccup is not", () => {
    const fail = () => {
      server.socket.onclose?.({ code: 1006 });
      vi.advanceTimersByTime(10_000);
    };
    fail();
    fail();
    expect(server.normalRequests).toBe(0);
    fail();
    fail();
    expect(server.normalRequests).toBe(2);
    server.send({ type: "hello" }); // it works after all
    fail();
    expect(server.normalRequests).toBe(2);
  });
});

describe("a device without network", () => {
  it("stops trying, and reconnects at once when the network is back", () => {
    server.send({ type: "hello" });
    server.ball(7);
    server.connection.goOffline();
    vi.advanceTimersByTime(60_000);
    expect(server.sockets).toHaveLength(1);
    expect(server.statuses.at(-1)).toBe("offline");
    server.connection.wake();
    expect(server.sockets).toHaveLength(2);
    expect(server.socket.since).toBe(7);
  });

  it("does not reconnect when the page becomes visible and all is well", () => {
    server.send({ type: "hello" });
    server.connection.wake();
    expect(server.sockets).toHaveLength(1);
  });
});
