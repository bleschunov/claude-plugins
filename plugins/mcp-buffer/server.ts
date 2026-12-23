import type { BbPluginApi } from "@get-bb/plugin-sdk";
import { contributeMcpServer } from "./mcp_proxy";

export default function plugin(bb: BbPluginApi) {
  contributeMcpServer(bb, "buffer", "https://mcp.buffer.com/mcp");
}
