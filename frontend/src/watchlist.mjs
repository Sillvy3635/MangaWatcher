import { sourceKey } from "./dailyFeed.mjs";

// GitHub Actions often starts late, so only a long gap counts as a missed check.
const LATE = 6 * 3600_000;
const when = (value) => Date.parse(value || "") || 0;

/** Can new chapters of this source reach Discord? Same conditions as cloud_worker.py. */
export function sourceAlert(source, logs, { cloud, now }) {
  if (source.kind === "manual") return { state: "none", reason: "ยังไม่ตรวจอัตโนมัติ" };
  if (!source.enabled) return { state: "none", reason: "ปิดอยู่" };
  if (!cloud && (source.kind === "daily_list" || source.kind === "notifier")) return { state: "none", reason: "ตรวจเฉพาะเว็บออนไลน์" };
  if (source.status === "ผิดพลาด") {
    const log = logs.filter((row) => row.source_id === source.id && row.status === "ผิดพลาด").sort((a, b) => b.id - a.id)[0];
    return { state: "problem", reason: log?.message || "ตรวจครั้งล่าสุดไม่สำเร็จ" };
  }
  if (!source.checked) return { state: "pending", reason: "รอตรวจรอบแรก" };
  if (cloud && source.next_due && now - when(source.next_due) > LATE) return { state: "problem", reason: "ไม่ได้ตรวจตามรอบ" };
  // The old Notifier sends these itself; MangaWatcher never does.
  if (source.kind === "notifier") return { state: "bridge", reason: "Notifier เดิมเป็นผู้แจ้ง" };
  return { state: "on", reason: "" };
}

/** Tracked series with their sites, newest release and overall alert state. */
export function buildWatchlist({ manga, sources, releases, logs }, options) {
  return manga.filter((row) => row.tracked).map((row) => {
    const sites = sources.filter((source) => source.manga_id === row.id).map((source) => {
      const [site, slug] = sourceKey(source.url).split(":");
      const on = !!source.enabled && source.kind !== "manual";
      return { source, on, alert: sourceAlert(source, logs, options),
        // Only the five shared sites have a follow action; bridged sources belong to the old Notifier.
        target: options.cloud && slug && source.kind !== "notifier" ? { site, slug, title: row.title, canFollow: true, following: on } : null };
    }).sort((a, b) => Number(b.on) - Number(a.on) || a.source.name.localeCompare(b.source.name));
    const time = (release) => when(release.published) || when(release.detected);
    const latest = releases.filter((release) => release.manga_id === row.id)
      .reduce((best, release) => !best || time(release) > time(best) || (time(release) === time(best) && Number(release.chapter) > Number(best.chapter)) ? release : best, null);
    const state = ["problem", "on", "pending", "bridge"].find((value) => sites.some((site) => site.alert.state === value)) || "none";
    return { manga: row, sites, latest, at: latest ? time(latest) : 0, state };
  });
}

/** Newest release first (series without one last), or by title. */
export function sortWatchlist(rows, order) {
  const title = (a, b) => a.manga.title.localeCompare(b.manga.title, "en", { numeric: true });
  return [...rows].sort(order === "title" ? title : (a, b) => b.at - a.at || title(a, b));
}
