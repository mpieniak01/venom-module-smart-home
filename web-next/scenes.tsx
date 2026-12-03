"use client";

import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";

import { api, type DetailsCopy } from "./devices";

type Scene = { id: string; name: string; available: boolean };

export function Scenes({ copy, offline, refresh }: {
  copy: DetailsCopy; offline: boolean; refresh: () => void;
}) {
  const [items, setItems] = useState<Scene[]>();
  const [pending, setPending] = useState<string>();
  const [message, setMessage] = useState<"loadError" | "actionError" | "accepted">();
  const [attempt, setAttempt] = useState(0);
  const label = copy.scenes;

  useEffect(() => {
    if (offline) return;
    const controller = new AbortController();
    void fetch(api + "/scenes", { cache: "no-store", signal: controller.signal }).then(async response => {
      if (!response.ok) throw new Error("Scenes request failed");
      const scenes: Scene[] = await response.json();
      if (!controller.signal.aborted) setItems(scenes);
    }).catch(() => {
      if (!controller.signal.aborted) setMessage("loadError");
    });
    return () => controller.abort();
  }, [offline, attempt]);

  async function activate(scene: Scene) {
    setPending(scene.id);
    setMessage(undefined);
    try {
      const response = await fetch(api + "/scenes/" + encodeURIComponent(scene.id) + "/activate", {
        method: "POST",
      });
      if (!response.ok) throw new Error("Scene activation failed");
      setMessage("accepted");
      refresh();
    } catch {
      setMessage("actionError");
    } finally {
      setPending(undefined);
    }
  }

  return (
    <div className="space-y-3">
      {offline ? <p role="status">{copy.unavailable}</p> : message === "loadError" ? (
        <div className="space-y-2" role="status">
          <p>{label.loadError}</p>
          <Button type="button" variant="outline" onClick={() => {
            setMessage(undefined);
            setAttempt(value => value + 1);
          }}>{copy.retry}</Button>
        </div>
      ) : items === undefined ? <p role="status">{label.loading}</p> :
        items.length === 0 ? <p>{label.empty}</p> : (
          <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {items.map(scene => (
              <li key={scene.id}>
                <Button type="button" variant="outline" className="w-full justify-start"
                  disabled={Boolean(pending) || !scene.available} onClick={() => void activate(scene)}>
                  {scene.name}
                </Button>
              </li>
            ))}
          </ul>
        )}
      {pending && <p role="status">{label.sending}</p>}
      {!offline && message && message !== "loadError" && <p role="status">{label[message]}</p>}
    </div>
  );
}
