import test from "node:test";
import assert from "node:assert/strict";
import { startSync } from "../src/sync.ts";

function setup(t) {
  t.mock.timers.enable({ apis: ["setTimeout", "setInterval"] });
  globalThis.window = Object.assign(new EventTarget(), {
    setTimeout, clearTimeout, setInterval, clearInterval,
  });
  t.after(() => { delete globalThis.window; });
  const start = () => {
    const sockets = [];
    const refresh = t.mock.fn();
    const stop = startSync(() => {
      const socket = { close: t.mock.fn() };
      sockets.push(socket);
      return socket;
    }, refresh);
    return { sockets, stop, count: () => refresh.mock.callCount() };
  };
  return { start, tick: ms => t.mock.timers.tick(ms) };
}

test("two clients, missed change, reconnect and cleanup", t => {
  const { start, tick } = setup(t);
  const a = start(), b = start();
  tick(1);
  const first = a.sockets[0];
  first.onopen();
  b.sockets[0].onopen();
  tick(16_000);
  assert.equal(a.count(), 1);
  first.onclose();
  b.sockets[0].onmessage({ data: "changed" });
  tick(1_000);
  a.sockets[1].onopen();
  first.onmessage({ data: "changed" });
  first.onclose();
  assert.equal(a.count(), 2);
  assert.equal(b.count(), 2);
  a.stop();
  b.stop();
  tick(60_000);
  assert.equal(a.sockets.length, 2);
  assert.equal(a.count(), 2);
});

test("backoff keeps one fallback interval until recovery", t => {
  const { start, tick } = setup(t);
  const a = start();
  tick(1);
  for (const delay of [1000, 2000, 4000, 8000, 16000, 30000, 30000]) {
    const before = a.sockets.length;
    a.sockets.at(-1).onclose();
    tick(delay - 1);
    assert.equal(a.sockets.length, before);
    tick(1);
    assert.equal(a.sockets.length, before + 1);
  }
  assert.equal(a.count(), 6);
  a.sockets.at(-1).onopen();
  tick(16_000);
  assert.equal(a.count(), 7);
  a.stop();
});

test("heartbeat extends watchdog without fetching, silence triggers recovery", t => {
  const { start, tick } = setup(t);
  const a = start();
  tick(1);
  const socket = a.sockets[0];
  socket.onopen();
  tick(30_000);
  socket.onmessage({ data: "heartbeat" });
  tick(44_999);
  assert.equal(socket.close.mock.callCount(), 0);
  assert.equal(a.count(), 1);
  tick(1);
  assert.equal(socket.close.mock.callCount(), 1);
  window.dispatchEvent(new Event("online"));
  assert.equal(a.sockets.length, 2);
  tick(10_000);
  assert.equal(a.sockets[1].close.mock.callCount(), 1);
  a.stop();
});

test("immediate cleanup prevents StrictMode double connection", t => {
  const { start, tick } = setup(t);
  const a = start();
  a.stop();
  tick(20_000);
  assert.equal(a.sockets.length, 0);
  assert.equal(a.count(), 0);
});
