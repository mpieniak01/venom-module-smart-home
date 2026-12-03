const connectionIssues = {
  home_assistant_unreachable: "offline",
  home_assistant_auth: "auth",
  home_assistant_error: "homeAssistantError",
  local_access_required: "operatorAccess",
  OPERATOR_ACCESS_DENIED: "operatorAccess",
  not_configured: "config",
} as const;

export type ConnectionIssue = (typeof connectionIssues)[keyof typeof connectionIssues] | "venom";

export async function readConnectionIssue(response: Pick<Response, "json">) {
  const payload: unknown = await response.json().catch(() => null);
  if (!payload || typeof payload !== "object" || !("detail" in payload)) return undefined;
  const detail = payload.detail;
  const code = detail && typeof detail === "object" && "reason_code" in detail ? detail.reason_code : detail;
  if (typeof code !== "string" || !Object.hasOwn(connectionIssues, code)) return undefined;
  return connectionIssues[code as keyof typeof connectionIssues];
}
