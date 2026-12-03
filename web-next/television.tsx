"use client";

import { Music, Volume1, Volume2, VolumeX } from "lucide-react";
import { useState } from "react";
import { Button } from "@/components/ui/button";

import type { DetailsCopy, Device, DeviceCommand } from "./devices";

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
        <form className="space-y-2" onSubmit={async (event) => {
          event.preventDefault();
          if (!app || disabled || launchStatus === "launching") return;
          setLaunchStatus("launching");
          const accepted = await submit({ endpoint: "television", data: { action: "app", option: app } });
          setLaunchStatus(accepted ? "launched" : "launchFailed");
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
          <Button type="submit" variant="outline" aria-disabled={!app || disabled || launchStatus === "launching"}
            className="min-h-11 aria-disabled:cursor-not-allowed aria-disabled:opacity-60">
            {copy.launch}
          </Button>
          <p role="status" className="min-h-5 text-sm text-theme-secondary">
            {launchStatus && copy[launchStatus]}
          </p>
        </form>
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
