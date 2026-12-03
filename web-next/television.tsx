"use client";

import { AppWindow, Music, Play, Volume1, Volume2, VolumeX } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";

import type { DetailsCopy, Device, DeviceCommand } from "./devices";

function AppIcon({ name }: { name: string }) {
  if (name === "Netflix") {
    return <span aria-hidden className="text-2xl font-black leading-none" style={{ color: "#e50914" }}>N</span>;
  }
  if (name === "YouTube") {
    return (
      <span aria-hidden className="inline-flex items-center justify-center rounded-md"
        style={{ width: "2rem", height: "1.375rem", backgroundColor: "#e60012", color: "#ffffff" }}>
        <Play size={14} fill="currentColor" />
      </span>
    );
  }
  return <AppWindow aria-hidden size={24} />;
}

export function TelevisionDetails({ television, disabled, copy, submit }: {
  television: NonNullable<Device["television"]>;
  disabled: boolean;
  copy: DetailsCopy["television"];
  submit: (command: DeviceCommand) => Promise<boolean | undefined>;
}) {
  const muted = television.muted;
  const [selectedApp, setSelectedApp] = useState("");
  const [launchStatus, setLaunchStatus] = useState<"launching" | "launched" | "launchFailed">();
  const app = television.apps.includes(selectedApp) ? selectedApp : "";
  const launching = launchStatus === "launching";

  async function launch(option: string) {
    if (!option || disabled || launching) return;
    setLaunchStatus("launching");
    const accepted = await submit({ endpoint: "television", data: { action: "app", option } });
    setLaunchStatus(accepted ? "launched" : "launchFailed");
  }
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        {television.volume_step && (
          <>
            <Button type="button" variant="outline" size="sm" disabled={disabled}
              onClick={() => void submit({ endpoint: "television", data: { action: "volume_down" } })}>
              <Volume1 aria-hidden />{copy.down}
            </Button>
            <Button type="button" variant="outline" size="sm" disabled={disabled}
              onClick={() => void submit({ endpoint: "television", data: { action: "volume_up" } })}>
              <Volume2 aria-hidden />{copy.up}
            </Button>
          </>
        )}
        {muted !== null && (
          <Button type="button" variant="outline" size="sm" disabled={disabled}
            onClick={() => void submit({ endpoint: "television", data: { action: "mute", muted: !muted } })}>
            <VolumeX aria-hidden />{muted ? copy.unmute : copy.mute}
          </Button>
        )}
      </div>
      {television.apps.length > 0 && (
        <div className="space-y-2">
          {television.apps.length <= 2 ? (
            <div className="flex flex-wrap gap-2" role="group" aria-label={copy.apps}>
              {television.apps.map(option => (
                <Button key={option} type="button" variant="outline" aria-disabled={disabled || launching}
                  className="flex-1 flex-col justify-center aria-disabled:cursor-not-allowed aria-disabled:opacity-60"
                  style={{ minHeight: "4.5rem", minWidth: "5rem" }}
                  onClick={() => void launch(option)}>
                  <AppIcon name={option} />
                  <span className="text-xs">{option}</span>
                </Button>
              ))}
            </div>
          ) : (
            <form className="space-y-2" onSubmit={(event) => {
              event.preventDefault();
              void launch(app);
            }}>
              <label className="block space-y-1 text-sm text-theme-secondary">
                <span>{copy.apps}</span>
                <select className="block w-full rounded-md border border-theme bg-theme-surface px-2 py-2 text-theme-primary"
                  value={app} disabled={disabled} onChange={(event) => {
                    setSelectedApp(event.target.value);
                    setLaunchStatus(undefined);
                  }}>
                  <option value="" disabled>{copy.choose}</option>
                  {television.apps.map(option => <option key={option} value={option}>{option}</option>)}
                </select>
              </label>
              <Button type="submit" variant="outline" aria-disabled={!app || disabled || launching}
                className="min-h-11 aria-disabled:cursor-not-allowed aria-disabled:opacity-60">
                {copy.launch}
              </Button>
            </form>
          )}
          <p role="status" className="min-h-5 text-sm text-theme-secondary">
            {launchStatus && copy[launchStatus]}
          </p>
        </div>
      )}
      {television.music && (
        <Button type="button" variant="outline" size="sm" disabled={disabled}
          onClick={() => void submit({ endpoint: "television", data: { action: "music" } })}>
          <Music aria-hidden />{copy.music}
        </Button>
      )}
    </div>
  );
}
