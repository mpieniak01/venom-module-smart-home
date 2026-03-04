"use client";

import { FormEvent, useEffect, useState } from "react";

import de from "./i18n/de.json";
import en from "./i18n/en.json";
import pl from "./i18n/pl.json";

type Dict = {
  title: string;
  subtitle: string;
  placeholder: string;
  send: string;
  history: string;
  audit: string;
  health: string;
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

const dictByLang: Record<string, Dict> = { pl, en, de };

export default function GoogleHomeModulePage() {
  const [lang, setLang] = useState<"pl" | "en" | "de">("pl");
  const [command, setCommand] = useState("");
  const [commands, setCommands] = useState<CommandRecord[]>([]);
  const [audit, setAudit] = useState<AuditRecord[]>([]);
  const [health, setHealth] = useState("-");

  const t = dictByLang[lang];

  async function refresh() {
    const [commandsResp, auditResp, healthResp] = await Promise.all([
      fetch("/api/v1/google-home/commands", { headers: { "X-Authenticated-User": "ui-user" } }),
      fetch("/api/v1/google-home/audit", { headers: { "X-Authenticated-User": "ui-user" } }),
      fetch("/api/v1/google-home/bridge/healthcheck", {
        method: "POST",
        headers: { "X-Authenticated-User": "ui-user" },
      }),
    ]);

    if (commandsResp.ok) {
      const data = await commandsResp.json();
      setCommands(data.items ?? []);
    }
    if (auditResp.ok) {
      const data = await auditResp.json();
      setAudit(data.items ?? []);
    }
    if (healthResp.ok) {
      const data = await healthResp.json();
      setHealth(`${data.status} (${data.mode})`);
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
        "X-Authenticated-User": "ui-user",
      },
      body: JSON.stringify({ text: command }),
    });
    setCommand("");
    await refresh();
  }

  return (
    <main style={{ padding: 24, display: "grid", gap: 16 }}>
      <header>
        <h1>{t.title}</h1>
        <p>{t.subtitle}</p>
        <label>
          Lang: {" "}
          <select value={lang} onChange={(e) => setLang(e.target.value as "pl" | "en" | "de")}>
            <option value="pl">PL</option>
            <option value="en">EN</option>
            <option value="de">DE</option>
          </select>
        </label>
      </header>

      <form onSubmit={onSubmit} style={{ display: "flex", gap: 8 }}>
        <input
          value={command}
          onChange={(e) => setCommand(e.target.value)}
          placeholder={t.placeholder}
          style={{ flex: 1, padding: 10 }}
        />
        <button type="submit">{t.send}</button>
      </form>

      <section>
        <h3>{t.health}: {health}</h3>
      </section>

      <section>
        <h3>{t.history}</h3>
        <ul>
          {commands.map((item) => (
            <li key={item.command_id}>
              {item.original_text} | {item.status} | {new Date(item.updated_at).toLocaleString()}
            </li>
          ))}
        </ul>
      </section>

      <section>
        <h3>{t.audit}</h3>
        <ul>
          {audit.map((item) => (
            <li key={item.audit_id}>
              {item.original_text} | {item.result} | {new Date(item.timestamp).toLocaleString()}
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
