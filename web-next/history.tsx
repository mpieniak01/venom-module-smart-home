"use client";

import type { Chart } from "chart.js";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";

import { api, displayMode, type DetailsCopy, type Device, type Metric } from "./devices";

export type Period = "24h" | "7d";
type Point = { at: string; state: string };
type Series = {
  kind: "state" | "mode" | "reading" | "event" | "daily_energy" | Metric;
  points: Point[];
  label?: string;
  unit?: string;
  chart?: boolean;
};
type FetchState = { key: string; series?: Series[]; error?: true };

function HistoryChart({ points, language, label, unit, daily }: {
  points: Point[]; language: string; label: string; unit?: string; daily: boolean;
}) {
  const canvas = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    let chart: Chart | undefined;
    let cancelled = false;
    void import("chart.js/auto").then(({ default: Chart }) => {
      if (cancelled || !canvas.current) return;
      const date = new Intl.DateTimeFormat(language, daily ? { day: "numeric", month: "short" } :
        { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
      chart = new Chart(canvas.current, {
        type: daily ? "bar" : "line",
        data: { datasets: [{
          label: unit ? label + " (" + unit + ")" : label,
          data: points.map(point => ({
            x: Date.parse(point.at),
            y: point.state.trim() && Number.isFinite(Number(point.state)) ? Number(point.state) : null,
          })),
          borderColor: "#38bdf8", backgroundColor: "#38bdf8", pointRadius: points.length > 1 ? 0 : 3,
        }] },
        options: {
          animation: false, parsing: false, maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: { callbacks: { title: items => items.length ? date.format(items[0].parsed.x ?? 0) : "" } },
          },
          scales: {
            x: { type: "linear", ticks: { maxTicksLimit: 5, callback: value => date.format(Number(value)) },
              offset: daily },
            y: { title: { display: Boolean(unit), text: unit }, beginAtZero: true },
          },
        },
      });
    }).catch(() => undefined);
    return () => { cancelled = true; chart?.destroy(); };
  }, [points, language, daily, label, unit]);

  return <div className="h-52"><canvas ref={canvas} role="img" aria-label={label} /></div>;
}

const selectClass = "rounded-md border border-theme bg-theme-overlay-strong p-2 text-theme-primary";

export function History({ devices, deviceId, setDeviceId, period, setPeriod, revision, copy, language, states, offline }: {
  devices?: Device[]; deviceId: string; setDeviceId: (id: string) => void; period: Period;
  setPeriod: (period: Period) => void; revision: number; copy: DetailsCopy; language: string;
  states: Record<string, string>; offline: boolean;
}) {
  const selected = devices?.find(device => device.entity_id === deviceId) ?? devices?.[0];
  const target = selected?.entity_id;
  const [attempt, setAttempt] = useState(0);
  const key = `${target}/${period}/${revision}/${attempt}`;
  const [result, setResult] = useState<FetchState>();
  const series = result?.key === key ? result.series : undefined;
  const error = result?.key === key && result.error;
  const date = new Intl.DateTimeFormat(language, { dateStyle: "short", timeStyle: "short" });

  useEffect(() => {
    if (!target || offline) return;
    const controller = new AbortController();
    const params = new URLSearchParams({ device_id: target, range: period });
    void fetch(api + "/history?" + params, { signal: controller.signal, cache: "no-store" })
      .then(async response => {
        if (!response.ok) throw new Error("History request failed");
        const series: Series[] = await response.json();
        if (!controller.signal.aborted) setResult({ key, series });
      }).catch(() => {
        if (!controller.signal.aborted) setResult({ key, error: true });
      });
    return () => controller.abort();
  }, [target, period, offline, key]);

  const charts = series?.filter(item => item.points.length && (item.chart || item.kind === "pm25"));
  const rows = series?.flatMap(item =>
    item.points.map(point => ({ ...point, series: item }))
  ).sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
  const day = new Intl.DateTimeFormat(language, { dateStyle: "short" });
  const decimal = new Intl.NumberFormat(language, { maximumFractionDigits: 3 });

  function historyLabel(item: Series) {
    switch (item.kind) {
      case "state": return copy.state;
      case "mode": return selected?.vacuum_mode ? copy.cleaningMode : copy.mode;
      case "reading":
      case "event": return item.label ?? copy.measure;
      case "daily_energy": return copy.dailyEnergy;
      default: return copy.metrics[item.kind];
    }
  }

  function historyUnit(item: Series) {
    if (item.unit) return item.unit;
    if (item.kind === "state" || item.kind === "mode" || item.kind === "event" ||
        item.kind === "reading" || item.kind === "daily_energy") return undefined;
    return selected?.purifier?.measurements[item.kind]?.unit ?? (item.kind === "pm25" ? "µg/m³" : undefined);
  }

  function historyValue(item: Series, state: string) {
    if (item.kind === "event") return copy.detected;
    if (item.kind === "mode") return displayMode(state, copy);
    const unit = historyUnit(item);
    return unit && state.trim() && Number.isFinite(Number(state))
      ? decimal.format(Number(state)) + " " + unit : states[state] ?? state;
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-3">
        <label className="grid gap-1">{copy.device}
          <select className={selectClass} value={target ?? ""}
            onChange={event => setDeviceId(event.target.value)}>
            <option value="" disabled>{copy.choose}</option>
            {devices?.map(device => <option key={device.entity_id} value={device.entity_id}>{device.name}</option>)}
          </select>
        </label>
        <label className="grid gap-1">{copy.range}
          <select className={selectClass} value={period}
            onChange={event => setPeriod(event.target.value === "7d" ? "7d" : "24h")}>
            <option value="24h">{copy.day}</option>
            <option value="7d">{copy.week}</option>
          </select>
        </label>
      </div>
      {offline ? <p role="status">{copy.unavailable}</p> :
        !target ? <p>{copy.choose}</p> :
        error ? <div role="status"><p>{copy.failed}</p><Button variant="outline" type="button"
          onClick={() => setAttempt(value => value + 1)}>{copy.retry}</Button></div> :
        !rows ? <p role="status">{copy.reading}</p> :
        rows.length === 0 ? <p>{copy.empty}</p> : (
          <>
            {charts?.map((item, index) => {
              const label = item.kind === "pm25" ? copy.chart : historyLabel(item);
              return <HistoryChart key={label + index} points={item.points} language={language}
                label={label} unit={historyUnit(item)} daily={item.kind === "daily_energy"} />;
            })}
            {selected?.energy_history && !series?.some(item => item.kind === "daily_energy" && item.points.length) &&
              <p className="text-sm text-theme-secondary">{copy.noDailyEnergy}</p>}
            <div role="region" aria-label={copy.history} tabIndex={0} className="max-h-[28rem] overflow-auto">
              <table className="w-full text-left text-sm">
                <thead><tr><th scope="col" className="p-2">{copy.time}</th>
                  <th scope="col" className="p-2">{copy.measure}</th>
                  <th scope="col" className="p-2">{copy.value}</th></tr></thead>
                <tbody>{rows.map((row, index) => (
                  <tr key={row.series.kind + row.at + index} className="border-t border-theme">
                    <td className="whitespace-nowrap p-2"><time dateTime={row.at}>
                      {(row.series.kind === "daily_energy" ? day : date).format(new Date(row.at))}
                    </time></td>
                    <td className="p-2">{historyLabel(row.series)}</td>
                    <td className="p-2">{historyValue(row.series, row.state)}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          </>
        )}
    </div>
  );
}
