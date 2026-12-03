import assert from "node:assert/strict";
import { test } from "node:test";

import { readConnectionIssue } from "../web-next/connection.ts";

test("identifies Home Assistant outages, access failures and missing Venom configuration", async () => {
  for (const [detail, expected] of [
    ["home_assistant_unreachable", "offline"],
    ["home_assistant_auth", "auth"],
    ["home_assistant_error", "homeAssistantError"],
    ["local_access_required", "operatorAccess"],
    [{ reason_code: "OPERATOR_ACCESS_DENIED" }, "operatorAccess"],
    ["not_configured", "config"],
  ]) {
    assert.equal(await readConnectionIssue(Response.json({ detail })), expected);
  }
});

test("distinguishes proxy and command errors from Home Assistant availability", async () => {
  for (const response of [
    new Response("Bad Gateway", { status: 502 }),
    Response.json({ detail: "device_unavailable" }, { status: 409 }),
    Response.json({ detail: { reason_code: "optional_module_unavailable" } }, { status: 503 }),
    Response.json({ detail: "constructor" }, { status: 502 }),
  ]) {
    assert.equal(await readConnectionIssue(response), undefined);
  }
});
