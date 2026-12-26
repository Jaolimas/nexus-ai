// Um Chrome sem janela, com perfil próprio e descartável, controlado pelo protocolo de depuração.
import { spawn } from "node:child_process";
import { existsSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const candidates = [
  process.env.CHROME_PATH,
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
  "/usr/bin/google-chrome",
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
];

export async function withBrowser(work) {
  const path = candidates.find((item) => item && existsSync(item));
  if (!path) throw new Error("Chrome não encontrado. Informe CHROME_PATH.");
  const profile = mkdtempSync(join(tmpdir(), "nexus-pdf-"));
  const child = spawn(path, [
    "--headless=new",
    "--remote-debugging-port=0",
    `--user-data-dir=${profile}`,
    "--no-first-run",
    "--hide-scrollbars",
    "--lang=pt-BR",
    "about:blank",
  ]);
  try {
    const endpoint = await new Promise((resolve, reject) => {
      let text = "";
      child.stderr.on("data", (chunk) => {
        text += chunk;
        const found = text.match(/ws:\/\/\S+/);
        if (found) resolve(found[0]);
      });
      child.on("exit", () => reject(new Error(`O Chrome fechou: ${text}`)));
    });
    const list = `http://${new URL(endpoint).host}/json/list`;
    const page = (await (await fetch(list)).json()).find(
      ({ type }) => type === "page",
    );
    const socket = new WebSocket(page.webSocketDebuggerUrl);
    await new Promise((resolve) => (socket.onopen = resolve));
    const waiting = new Map();
    const problems = [];
    let last = 0;
    socket.onmessage = ({ data }) => {
      const message = JSON.parse(data);
      if (message.method === "Runtime.exceptionThrown")
        problems.push(message.params.exceptionDetails.text);
      if (
        message.method === "Log.entryAdded" &&
        message.params.entry.level === "error"
      )
        problems.push(message.params.entry.text);
      const pending = waiting.get(message.id);
      if (!pending) return;
      waiting.delete(message.id);
      if (message.error) pending.reject(new Error(message.error.message));
      else pending.resolve(message.result);
    };
    const send = (method, params = {}) =>
      new Promise((resolve, reject) => {
        waiting.set(++last, { resolve, reject });
        socket.send(JSON.stringify({ id: last, method, params }));
      });
    const run = async (expression) => {
      const { result, exceptionDetails } = await send("Runtime.evaluate", {
        expression,
        awaitPromise: true,
        returnByValue: true,
      });
      if (exceptionDetails)
        throw new Error(exceptionDetails.exception?.description);
      return result.value;
    };
    const until = async (expression) => {
      for (let tries = 0; tries < 200; tries++) {
        if (await run(expression).catch(() => false)) return;
        await new Promise((resolve) => setTimeout(resolve, 100));
      }
      throw new Error(`Tempo esgotado: ${expression}`);
    };
    const open = async (url) => {
      await send("Page.navigate", { url });
      await until(
        `location.href !== "about:blank" && document.readyState === "complete"`,
      );
    };
    await Promise.all(
      ["Page", "Runtime", "Log"].map((d) => send(`${d}.enable`)),
    );
    await work({ send, run, until, open, problems });
    await send("Browser.close").catch(() => {});
  } finally {
    child.kill();
    await new Promise((resolve) => setTimeout(resolve, 800));
    rmSync(profile, { recursive: true, force: true, maxRetries: 5 });
  }
}
