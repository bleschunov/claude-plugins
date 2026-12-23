import type { BbPluginApi } from "@get-bb/plugin-sdk";
import { contributeMcpServer } from "./mcp_proxy";

export default function plugin(bb: BbPluginApi) {
  contributeMcpServer(bb, "google-sheets", "https://sheetsmcp.googleapis.com/mcp/v1");
}
