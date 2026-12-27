export const SITES = { thunder: "Thunder Scans", qi: "QiManga", mgeko: "Mgeko", asura: "Asura Scans", mangadex: "MangaDex" };
const HOSTS = { "en-thunderscans.com": "thunder", "qimanga.com": "qi", "www.mgeko.cc": "mgeko", "asurascans.com": "asura", "mangadex.org": "mangadex", "www.mangadex.org": "mangadex" };
const bangkokDay = new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Bangkok", year: "numeric", month: "2-digit", day: "2-digit" });

export const dayKey = (value) => {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "" : bangkokDay.format(date);
};
// Same rule as _title_key in site_feeds.py, so stars match the Discord digest.
export const titleKey = (value) => value.normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");

/** Collapse consecutive whole chapters: 486, 487, 488 -> 486–488. */
export function chapterRanges(chapters) {
  const runs = [];
  for (const value of [...new Set(chapters)].sort((a, b) => Number(a) - Number(b))) {
    const last = runs.at(-1);
    if (last && !value.includes(".") && !last[1].includes(".") && Number(value) === Number(last[1]) + 1) last[1] = value;
    else runs.push([value, value]);
  }
  return runs.map(([a, b]) => a === b ? a : `${a}–${b}`).join(", ");
}

/** Build a check for tracked series, by title/alias or by the series URL of its source. */
function trackedMatcher(manga, sources) {
  const tracked = new Map(manga.filter((row) => row.tracked).map((row) => [row.id, row]));
  const names = new Set([...tracked.values()].flatMap((row) => `${row.title}|${row.aliases || ""}`.split("|")).map(titleKey).filter(Boolean));
  const slugs = new Set();
  for (const source of sources) {
    if (!tracked.has(source.manga_id)) continue;
    try {
      const url = new URL(source.url), site = HOSTS[url.hostname];
      const parts = url.pathname.replace(/\/$/, "").split("/");
      // MangaDex uses /title/<id>/<optional name>.
      const slug = site === "mangadex" ? parts[2] : parts.at(-1);
      // Asura adds a changing 8-character code to its series URLs.
      if (site) slugs.add(`${site}:${site === "asura" ? slug.replace(/-[0-9a-f]{8}$/, "") : slug}`);
    } catch { /* A source without a usable URL cannot match by slug. */ }
  }
  return (item) => names.has(titleKey(item.title)) || slugs.has(`${item.site}:${item.slug}`);
}
const isNovel = (title) => /\[novel\]/i.test(title);

/** Series whose opening chapter appeared after `since`, newest first. */
export function listNewSeries(items, since, manga, sources) {
  const tracked = trackedMatcher(manga, sources);
  return items.filter((item) => Date.parse(item.at) >= since)
    .map((item) => ({ ...item, key: `${item.site}:${titleKey(item.title) || item.title}`, novel: isNovel(item.title), tracked: tracked(item) }))
    .sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
}

/** Group one Bangkok day's entries by site and series: tracked first, then newest. */
export function groupDay(items, day, manga, sources) {
  const tracked = trackedMatcher(manga, sources);
  const groups = new Map();
  for (const item of items) {
    if (dayKey(item.at) !== day) continue;
    const key = `${item.site}:${titleKey(item.title) || item.title}`;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(item);
  }
  return [...groups].map(([key, members]) => {
    const newest = members.reduce((a, b) => {
      const gap = Date.parse(b.at) - Date.parse(a.at);
      return gap > 0 || (gap === 0 && Number(b.chapter || 0) > Number(a.chapter || 0)) ? b : a;
    });
    const free = members.filter((item) => item.chapter && !item.premium).map((item) => item.chapter);
    return {
      key, site: newest.site, title: newest.title, url: newest.url, at: newest.at,
      free: chapterRanges(free),
      paid: chapterRanges(members.filter((item) => item.chapter && item.premium && !free.includes(item.chapter)).map((item) => item.chapter)),
      novel: isNovel(newest.title),
      tracked: members.some(tracked),
    };
  }).sort((a, b) => Number(b.tracked) - Number(a.tracked) || Date.parse(b.at) - Date.parse(a.at));
}
