export function startSync(open: () => WebSocket, refresh: () => void) {
  let socket: WebSocket | undefined;
  let delay = 1_000;
  let watchdog: number;
  let reconnect: number;
  let polling: number | undefined;

  function fallback() {
    polling ??= window.setInterval(refresh, 15_000);
  }

  function disconnect() {
    window.clearTimeout(watchdog);
    const previous = socket;
    socket = undefined;
    previous?.close();
    fallback();
    reconnect = window.setTimeout(connect, delay);
    delay = Math.min(delay * 2, 30_000);
  }

  function monitor() {
    window.clearTimeout(watchdog);
    watchdog = window.setTimeout(disconnect, 45_000);
  }

  function connect() {
    try {
      socket = open();
    } catch {
      disconnect();
      return;
    }
    const current = socket;
    watchdog = window.setTimeout(disconnect, 10_000);
    current.onopen = () => {
      if (socket !== current) return;
      window.clearInterval(polling);
      polling = undefined;
      delay = 1_000;
      monitor();
      refresh();
    };
    current.onmessage = (event) => {
      if (socket !== current) return;
      monitor();
      if (event.data === "changed") refresh();
    };
    current.onclose = () => {
      if (socket === current) disconnect();
    };
  }

  function resume() {
    if (!socket) {
      window.clearTimeout(reconnect);
      connect();
    }
    refresh();
  }

  fallback();
  reconnect = window.setTimeout(connect, 0);
  window.addEventListener("online", resume);
  return () => {
    window.removeEventListener("online", resume);
    window.clearInterval(polling);
    window.clearTimeout(reconnect);
    window.clearTimeout(watchdog);
    const previous = socket;
    socket = undefined;
    previous?.close();
  };
}
