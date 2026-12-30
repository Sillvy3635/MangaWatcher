import type { Manga, Source } from "./types";

export type FollowSource = Pick<Source, "manga_id" | "url" | "kind" | "enabled">;
export type DailySite = "thunder" | "qi" | "mgeko" | "asura" | "mangadex";
export type DailyItem = { site: DailySite; title: string; slug: string; chapter: string; url: string; premium: boolean; at: string };
export type DailyFeed = { started: string | null; checked: Partial<Record<DailySite, string>>; items: DailyItem[]; newSeries?: DailyItem[]; covers?: Record<string, string> };
export type NewSeries = DailyItem & { key: string; free: string; paid: string; novel: boolean; tracked: boolean; canFollow: boolean; following: boolean };
export type SeriesRow = { key: string; site: DailySite; slug: string; title: string; url: string; at: string; free: string; paid: string; novel: boolean; tracked: boolean; canFollow: boolean; following: boolean };
export type SeriesSort = "latest" | "tracked" | "title";

export const SITES: Record<DailySite, string>;
export function sourceKey(url: string): string;
export function seriesUrl(item: Pick<DailyItem, "site" | "slug" | "chapter" | "url">): string;
export function coverUrls(covers: Record<string, string> | undefined, sites: string[], names: string[]): string[];
export function dayKey(value: string | number | Date): string;
export function titleKey(value: string): string;
export function chapterRanges(chapters: string[]): string;
export function listNewSeries(items: DailyItem[], since: number, manga: Pick<Manga, "id" | "title" | "aliases" | "tracked">[], sources: FollowSource[]): NewSeries[];
export function groupDay(items: DailyItem[], day: string, manga: Pick<Manga, "id" | "title" | "aliases" | "tracked">[], sources: FollowSource[]): SeriesRow[];
export function sortSeries(rows: SeriesRow[], order: SeriesSort): SeriesRow[];
