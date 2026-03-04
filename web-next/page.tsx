"use client";

import { FormEvent, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { useLanguage } from "@/lib/i18n";

import { de } from "./i18n/de";
import { en } from "./i18n/en";
import { pl } from "./i18n/pl";

type Lang = "pl" | "en" | "de";

type Dict = {
  title: string;
  subtitle: string;
  placeholder: string;
  send: string;
  history: string;
  audit: string;
  health: string;
  homeComponents: string;
  room: string;
  refresh: string;
  actionFailed: string;
  powerOn: string;
  powerOff: string;
  commandPrefix: string;
  auditPrefix: string;
  statuses: Record<string, string>;
};

type CommandRecord = {
  command_id: string;
  original_text: string;
  status: string;
  updated_at: string;
};

type AuditRecord = {
  audit_id: string;
  original_text: string;
  result: string;
  timestamp: string;
};

type UiAction =
  | "toggle"
  | "open_children"
  | "details"
  | "run_command"
  | "start"
  | "stop"
  | "return_to_base"
  | "toggle_group";
type UiQuickAction = "power_on" | "power_off";

type UiTone = "success" | "warn" | "error" | "muted";

type UiTileSnapshot = {
  id: string;
  entity_id: string;
  kind: "device" | "group" | "summary";
  title: string;
  subtitle: string;
  icon: string;
  state: string;
  tone: UiTone;
  actions: UiAction[];
  children: UiTileSnapshot[];
};

type UiSectionSnapshot = {
  id: string;
  title: string;
  layout: "grid" | "stack";
  columns: {
    mobile: number;
    tablet: number;
    desktop: number;
  };
  tiles: UiTileSnapshot[];
};

type UiSnapshot = {
  schema_version: number;
  view_id: "home_components";
  room_id: string;
  room_title: string;
  sections: UiSectionSnapshot[];
  generated_at: string;
};

const dictByLang: Record<Lang, Dict> = { pl, en, de };
const USER_HEADERS = { "X-Authenticated-User": "ui-user" };

const iconLabelMap: Record<string, string> = {
  "air-purifier": "AP",
  camera: "CM",
  purifier: "PF",
  vacuum: "VC",
  lights: "LG",
  lightbulb: "LB",
  nest: "NS",
};

function toneClass(tone: UiTone): string {
  if (tone === "success") {
    return "bg-emerald-500/20 text-emerald-300 border-emerald-500/30";
  }
  if (tone === "warn") {
    return "bg-yellow-500/20 text-yellow-300 border-yellow-500/30";
  }
  if (tone === "error") {
    return "bg-red-500/20 text-red-300 border-red-500/30";
  }
  return "bg-zinc-500/20 text-zinc-300 border-zinc-500/30";
}

function actionButtonClass(action: UiQuickAction): string {
  if (action === "power_on")
    return "border border-emerald-500/30 bg-emerald-500/10 text-emerald-200 hover:bg-emerald-500/20";
  return "border border-red-500/30 bg-red-500/10 text-red-200 hover:bg-red-500/20";
}

function formatTimestamp(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString();
}

function renderLogRow(prefix: string, text: string, status: string, ts: string, key: string) {
  return (
    <li
      key={key}
      className="flex items-center justify-between gap-3 rounded-lg border border-theme bg-theme-overlay-strong p-3"
    >
      <div className="min-w-0">
        <p className="text-sm font-medium text-theme-primary">
          <span className="mr-2 text-theme-muted">{prefix}</span>
          {text}
        </p>
        <p className="text-xs text-theme-muted">{formatTimestamp(ts)}</p>
      </div>
      <span className="pill-badge shrink-0 border border-theme bg-theme-overlay-strong text-theme-secondary">
        {status}
      </span>
    </li>
  );
}

function tileBaseClass(nested: boolean): string {
  if (nested) {
    return "glass-panel rounded-2xl box-subtle p-4 aspect-square min-h-[150px]";
  }
  return "glass-panel rounded-2xl box-subtle p-4 aspect-square min-h-[220px]";
}

export default function GoogleHomeModulePage() {
  const { language } = useLanguage();
  const [command, setCommand] = useState("");
  const [commands, setCommands] = useState<CommandRecord[]>([]);
  const [audit, setAudit] = useState<AuditRecord[]>([]);
  const [healthStatus, setHealthStatus] = useState("unknown");
  const [healthMode, setHealthMode] = useState("mock");
  const [snapshot, setSnapshot] = useState<UiSnapshot | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busyEntity, setBusyEntity] = useState<string | null>(null);

  const lang = (language === "en" || language === "de" ? language : "pl") as Lang;
  const t = dictByLang[lang];
  const quickActionLabelMap: Record<UiQuickAction, string> = {
    power_on: t.powerOn,
    power_off: t.powerOff,
  };

  const roomTitle = useMemo(() => snapshot?.room_title ?? t.room, [snapshot, t.room]);

  function localizeStatus(raw: string): string {
    const normalized = raw.trim().toLowerCase();
    return t.statuses[normalized] ?? raw;
  }

  async function refresh() {
    setError(null);
    const [commandsResp, auditResp, healthResp, snapshotResp] = await Promise.all([
      fetch("/api/v1/google-home/commands", { headers: USER_HEADERS }),
      fetch("/api/v1/google-home/audit", { headers: USER_HEADERS }),
      fetch("/api/v1/google-home/bridge/healthcheck", {
        method: "POST",
        headers: USER_HEADERS,
      }),
      fetch("/api/v1/google-home/ui/snapshot", { headers: USER_HEADERS }),
    ]);

    if (commandsResp.ok) {
      const data = (await commandsResp.json()) as { items?: CommandRecord[] };
      setCommands(data.items ?? []);
    }
    if (auditResp.ok) {
      const data = (await auditResp.json()) as { items?: AuditRecord[] };
      setAudit(data.items ?? []);
    }
    if (healthResp.ok) {
      const data = (await healthResp.json()) as { status: string; mode: string };
      setHealthStatus(data.status);
      setHealthMode(data.mode);
    }
    if (snapshotResp.ok) {
      const data = (await snapshotResp.json()) as UiSnapshot;
      setSnapshot(data);
    }
  }

  useEffect(() => {
    void refresh();
  }, []);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!command.trim()) return;

    await fetch("/api/v1/google-home/commands", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...USER_HEADERS,
      },
      body: JSON.stringify({ text: command }),
    });
    setCommand("");
    await refresh();
  }

  async function runTileAction(entityId: string, action: UiAction) {
    if (action === "details") {
      return;
    }
    setBusyEntity(entityId);
    setError(null);
    try {
      const resp = await fetch(`/api/v1/google-home/ui/actions/${encodeURIComponent(entityId)}`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...USER_HEADERS,
        },
        body: JSON.stringify({ action }),
      });
      if (!resp.ok) {
        setError(t.actionFailed);
      }
      await refresh();
    } catch {
      setError(t.actionFailed);
    } finally {
      setBusyEntity(null);
    }
  }

  function resolveBackendAction(tile: UiTileSnapshot, quickAction: UiQuickAction): UiAction | null {
    const available = new Set(tile.actions);
    const isOn = tile.state === "on" || tile.state === "running" || tile.state === "expanded";

    if (quickAction === "power_on") {
      if (isOn) return null;
      if (available.has("start")) return "start";
      if (available.has("toggle_group")) return "toggle_group";
      if (available.has("toggle")) return "toggle";
      return null;
    }

    if (!isOn && tile.state !== "unknown") return null;
    if (available.has("stop")) return "stop";
    if (available.has("return_to_base")) return "return_to_base";
    if (available.has("toggle_group")) return "toggle_group";
    if (available.has("toggle")) return "toggle";
    return null;
  }

  async function runQuickAction(tile: UiTileSnapshot, quickAction: UiQuickAction) {
    const backendAction = resolveBackendAction(tile, quickAction);
    if (!backendAction) return;
    await runTileAction(tile.entity_id, backendAction);
  }

  function renderTile(tile: UiTileSnapshot, nested = false): ReactNode {
    const isGroupExpanded = tile.kind === "group" && tile.state === "expanded";

    return (
      <article
        key={tile.id}
        className={tileBaseClass(nested)}
      >
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0 flex-1">
            <div className="flex items-start gap-2">
              <span className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-theme bg-theme-overlay-strong text-[11px] text-theme-secondary">
                {iconLabelMap[tile.icon] ?? "DV"}
              </span>
              <div className="min-w-0">
                <p className="text-xl font-semibold leading-tight text-theme-primary">
                  {tile.title}
                </p>
              </div>
            </div>
          </div>
          <span
            className={`pill-badge shrink-0 ${toneClass(tile.tone)}`}
          >
            {localizeStatus(tile.state)}
          </span>
        </div>

        <div className="mt-4 flex flex-wrap gap-2">
          {(["power_on", "power_off"] as UiQuickAction[]).map((quickAction) => {
            const backendAction = resolveBackendAction(tile, quickAction);
            const disabled =
              busyEntity === tile.entity_id || backendAction === null;
            return (
            <Button
              key={`${tile.id}-${quickAction}`}
              onClick={() => {
                void runQuickAction(tile, quickAction);
              }}
              disabled={disabled}
              variant="secondary"
              size="sm"
              className={`h-9 rounded-full px-4 text-sm font-semibold ${actionButtonClass(quickAction)} ${disabled ? "opacity-50" : "cursor-pointer"} `}
            >
              {quickActionLabelMap[quickAction]}
            </Button>
            );
          })}
        </div>

        {tile.children.length > 0 && isGroupExpanded ? (
          <div className="mt-4 grid gap-3 sm:grid-cols-2">
            {tile.children.map((child) => renderTile(child, true))}
          </div>
        ) : null}
      </article>
    );
  }

  return (
    <main className="space-y-6 px-4 py-4 text-[color:var(--text-primary)] md:px-6" data-testid="google-home-module">
      <section className="glass-panel rounded-2xl box-subtle p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="heading-h2">{t.title}</h1>
            <p className="text-sm text-theme-muted">{t.subtitle}</p>
          </div>
        </div>

        <form onSubmit={onSubmit} className="mt-4 flex flex-col gap-2 md:flex-row">
          <input
            value={command}
            onChange={(e) => setCommand(e.target.value)}
            placeholder={t.placeholder}
            className="w-full rounded-xl border border-theme bg-theme-overlay-strong px-3 py-2 text-sm text-theme-primary outline-none focus:border-theme-strong"
          />
          <div className="flex gap-2">
            <Button type="submit" variant="primary" size="sm">
              {t.send}
            </Button>
            <Button type="button" variant="outline" size="sm" onClick={() => void refresh()}>
              {t.refresh}
            </Button>
          </div>
        </form>

        <div className="mt-3 inline-flex items-center gap-2 rounded-full border border-cyan-500/30 bg-cyan-500/10 px-3 py-1 text-xs text-cyan-100">
          <span>{t.health}:</span>
          <span className="font-semibold uppercase tracking-wide">
            {localizeStatus(healthStatus)} ({localizeStatus(healthMode)})
          </span>
        </div>
      </section>

      {snapshot ? (
        <section className="glass-panel rounded-2xl box-subtle p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="heading-h2">{t.homeComponents}</h2>
            <span className="pill-badge">
              {t.room}: {roomTitle}
            </span>
          </div>

          {snapshot.sections.map((section) => (
            <div key={section.id} className="space-y-2">
              <p className="heading-h4 text-theme-secondary">{section.title}</p>
              <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">{section.tiles.map((tile) => renderTile(tile))}</div>
            </div>
          ))}
        </section>
      ) : null}

      {error ? (
        <section className="rounded-2xl border border-[color:var(--tone-danger-border)] bg-[color:var(--tone-danger-bg)] p-3 text-sm text-[color:var(--tone-danger-text)]">
          {error}
        </section>
      ) : null}

      <section className="grid gap-3 xl:grid-cols-2">
        <div className="glass-panel rounded-2xl box-subtle p-6">
          <h3 className="mb-4 heading-h2">{t.history}</h3>
          <ul className="max-h-[320px] space-y-2 overflow-auto pr-1">
            {commands.map((item) =>
              renderLogRow(
                t.commandPrefix,
                item.original_text,
                localizeStatus(item.status),
                item.updated_at,
                `cmd-${item.command_id}`,
              ),
            )}
          </ul>
        </div>

        <div className="glass-panel rounded-2xl box-subtle p-6">
          <h3 className="mb-4 heading-h2">{t.audit}</h3>
          <ul className="max-h-[320px] space-y-2 overflow-auto pr-1">
            {audit.map((item) =>
              renderLogRow(
                t.auditPrefix,
                item.original_text,
                localizeStatus(item.result),
                item.timestamp,
                `audit-${item.audit_id}`,
              ),
            )}
          </ul>
        </div>
      </section>
    </main>
  );
}
