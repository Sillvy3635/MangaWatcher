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

/** Identify the site and series of a source URL as "site:slug", or "" for other sites. */
export function sourceKey(value) {
  try {
    const url = new URL(value), site = HOSTS[url.hostname];
    if (!site) return "";
    const parts = url.pathname.replace(/\/$/, "").split("/");
    // MangaDex uses /title/<id>/<optional name>.
    const slug = site === "mangadex" ? parts[2] : parts.at(-1);
    // Asura adds a changing 8-character code to its series URLs.
    return `${site}:${site === "asura" ? slug.replace(/-[0-9a-f]{8}$/, "") : slug}`;
  } catch { return ""; }
}
/** Series whose own site is being checked for Discord alerts; a matching title elsewhere is not enough. */
function followedKeys(manga, sources) {
  const tracked = new Set(manga.filter((row) => row.tracked).map((row) => row.id));
  return new Set(sources.filter((row) => row.enabled && row.kind !== "manual" && tracked.has(row.manga_id)).map((row) => sourceKey(row.url)).filter(Boolean));
}
// A Thunder post without a chapter is a site notice, not a series.
const canFollow = (item) => /^[\w.~'-]+$/.test(item.slug) && (item.site !== "thunder" || !!item.chapter);

/** Link to the series page of an entry, not to the chapter; a site notice keeps its own link. */
export function seriesUrl(item) {
  if (!canFollow(item)) return item.url;
  if (item.site === "thunder") return `https://en-thunderscans.com/comics/${item.slug}/`;
  if (item.site === "qi") return `https://qimanga.com/series/${item.slug}`;
  if (item.site === "mgeko") return `https://www.mgeko.cc/manga/${item.slug}/`;
  if (item.site === "mangadex") return `https://mangadex.org/title/${item.slug}`;
  // Asura's changing code is only in the link, so cut the chapter part off.
  return item.url.replace(/\/chapter\/[^/]*\/?$/, "");
}

/** Build a check for tracked series, by title/alias or by the series URL of its source. */
function trackedMatcher(manga, sources) {
  const tracked = new Map(manga.filter((row) => row.tracked).map((row) => [row.id, row]));
  const names = new Set([...tracked.values()].flatMap((row) => `${row.title}|${row.aliases || ""}`.split("|")).map(titleKey).filter(Boolean));
  const slugs = new Set();
  for (const source of sources) {
    if (!tracked.has(source.manga_id)) continue;
    const key = sourceKey(source.url);
    if (key) slugs.add(key);
  }
  return (item) => names.has(titleKey(item.title)) || slugs.has(`${item.site}:${item.slug}`);
}
const isNovel = (title) => /\[novel\]/i.test(title);

/** Series whose opening chapter appeared after `since`, newest first. */
export function listNewSeries(items, since, manga, sources) {
  const tracked = trackedMatcher(manga, sources), followed = followedKeys(manga, sources);
  return items.filter((item) => Date.parse(item.at) >= since)
    .map((item) => ({ ...item, url: seriesUrl(item), free: item.premium ? "" : item.chapter, paid: item.premium ? item.chapter : "", key: `${item.site}:${titleKey(item.title) || item.title}`, novel: isNovel(item.title), tracked: tracked(item),
      canFollow: canFollow(item), following: followed.has(`${item.site}:${item.slug}`) }))
    .sort((a, b) => Date.parse(b.at) - Date.parse(a.at));
}

/** Cover links for any of the names: the given sites first, then the other sites' covers of the same title. */
export function coverUrls(covers, sites, names) {
  // Same rule as _cover_name in daily_digest.py.
  const keys = names.map((name) => name.replace(/\s*\[novel\]/gi, "")).filter(Boolean).map((name) => titleKey(name) || name);
  const order = [...new Set([...sites, "asura", "qi", "mangadex", "mgeko"])];
  return [...new Set(order.flatMap((site) => keys.map((key) => covers?.[`${site}:${key}`])).filter(Boolean))];
}

/** Order rows by newest, tracked first then newest, or title. */
export function sortSeries(rows, order) {
  const newest = (a, b) => Date.parse(b.at) - Date.parse(a.at);
  return [...rows].sort(order === "title" ? (a, b) => a.title.localeCompare(b.title, "en", { numeric: true }) || newest(a, b)
    : order === "tracked" ? (a, b) => Number(b.tracked) - Number(a.tracked) || newest(a, b) : newest);
}

/** Group one Bangkok day's entries, or every day's when `day` is "", by site and series: tracked first, then newest. */
export function groupDay(items, day, manga, sources) {
  const tracked = trackedMatcher(manga, sources), followed = followedKeys(manga, sources);
  const groups = new Map();
  for (const item of items) {
    const itemDay = dayKey(item.at);
    if (!itemDay || (day && itemDay !== day)) continue;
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
      key, site: newest.site, slug: newest.slug, title: newest.title, url: seriesUrl(newest), at: newest.at,
      free: chapterRanges(free),
      paid: chapterRanges(members.filter((item) => item.chapter && item.premium && !free.includes(item.chapter)).map((item) => item.chapter)),
      novel: isNovel(newest.title),
      tracked: members.some(tracked),
      canFollow: canFollow(newest), following: followed.has(`${newest.site}:${newest.slug}`),
    };
  }).sort((a, b) => Number(b.tracked) - Number(a.tracked) || Date.parse(b.at) - Date.parse(a.at));
}
