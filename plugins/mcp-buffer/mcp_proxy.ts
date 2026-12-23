import { execFile } from "node:child_process";
import { existsSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { promisify } from "node:util";
import type { BbPluginApi } from "@get-bb/plugin-sdk";

const HELP = "https://github.com/bleschunov/claude-plugins#mcp-servers";
const run = promisify(execFile);
const here = dirname(fileURLToPath(import.meta.url));
// a Git install runs the built dist/server.js, a path install runs server.ts itself
const script = [join(here, "auth.py"), join(here, "../auth.py")].find(existsSync) ?? "auth.py";
// bb started from the Dock does not see the shell's PATH
const PATH = [join(homedir(), ".local/bin"), "/opt/homebrew/bin", "/usr/local/bin", process.env.PATH].join(":");

/** Puts a remote MCP server behind a local route that adds the credentials `auth.py headers` prints. */
export function contributeMcpServer(bb: BbPluginApi, name: string, url: string) {
  let cached: { authorization: string; until: number } | undefined;

  async function authorization() {
    if (!cached || cached.until < Date.now()) {
      const { stdout } = await run("uv", ["run", "--quiet", "--script", script, "headers"], {
        env: { ...process.env, PATH },
        timeout: 60_000,
      });
      cached = { authorization: JSON.parse(stdout).Authorization, until: Date.now() + 45 * 60_000 };
    }
    return cached.authorization;
  }

  bb.http.route("GET", "/mcp", () => new Response(null, { status: 405 }));
  bb.http.route("POST", "/mcp", async (c) => {
    const body = await c.req.text();
    const headers = pick(c.req.raw.headers, "accept");
    const send = async () =>
      fetch(url, { method: "POST", headers: { ...headers, authorization: await authorization() }, body });

    try {
      let response = await send();
      if (response.status === 401) {
        await response.body?.cancel();
        cached = undefined;
        response = await send();
      }
      if (response.status === 401) throw new Error(`${name} rejected the saved credentials. Sign in again: ${HELP}`);
      return new Response(response.body, { status: response.status, headers: pick(response.headers) });
    } catch (error) {
      const stderr = (error as { stderr?: string }).stderr?.trim();
      const message = stderr || (error instanceof Error ? error.message : String(error));
      bb.log.warn(message);
      return c.json({ jsonrpc: "2.0", id: requestId(body), error: { code: -32000, message } });
    }
  });

  bb.agents.experimental_contributeMcpServers(() => [{ name, route: "/mcp" }]);
}

/** Keeps the content type, the MCP protocol headers and the names given. */
function pick(headers: Headers, ...names: string[]) {
  const kept: Record<string, string> = {};
  headers.forEach((value, key) => {
    if (key === "content-type" || key.startsWith("mcp-") || names.includes(key)) kept[key] = value;
  });
  return kept;
}

function requestId(body: string) {
  try {
    return JSON.parse(body).id ?? null;
  } catch {
    return null;
  }
}
