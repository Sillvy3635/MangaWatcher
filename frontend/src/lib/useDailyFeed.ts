import { useCallback, useEffect, useState } from "react";
import { api, cloudMode } from "../api";
import type { DailyFeed } from "../dailyFeed.mjs";

/** Load the shared daily feed and refresh it every five minutes. Cloud only. */
export function useDailyFeed() {
  const [feed, setFeed] = useState<DailyFeed | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(cloudMode);
  const [now, setNow] = useState(() => Date.now());
  const load = useCallback(async () => {
    setLoading(true);
    try {
      setFeed(await api<DailyFeed>("daily"));
      setError("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setNow(Date.now());
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    if (!cloudMode) return;
    const initial = window.setTimeout(() => void load(), 0);
    const timer = window.setInterval(() => void load(), 5 * 60_000);
    return () => { window.clearTimeout(initial); window.clearInterval(timer); };
  }, [load]);
  return { feed, error, loading, now, load };
}
