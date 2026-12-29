import type { FollowTarget } from "./FollowButton";
import type { AppState, Log, Manga, Release, Source } from "./types";

export type AlertState = "on" | "pending" | "problem" | "bridge" | "none";
export type SourceAlert = { state: AlertState; reason: string };
export type WatchSite = { source: Source; on: boolean; alert: SourceAlert; target: FollowTarget | null };
export type WatchRow = { manga: Manga; sites: WatchSite[]; latest: Release | null; at: number; state: AlertState };
export type WatchOptions = { cloud: boolean; now: number };

export function sourceAlert(source: Source, logs: Log[], options: WatchOptions): SourceAlert;
export function buildWatchlist(data: Pick<AppState, "manga" | "sources" | "releases" | "logs">, options: WatchOptions): WatchRow[];
export function sortWatchlist(rows: WatchRow[], order: "latest" | "title"): WatchRow[];
