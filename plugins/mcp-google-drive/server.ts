import type { BbPluginApi } from "@get-bb/plugin-sdk";
import { contributeMcpServer } from "./mcp_proxy";

export default function plugin(bb: BbPluginApi) {
  contributeMcpServer(bb, "google-drive", "https://drivemcp.googleapis.com/mcp/v1");
}
