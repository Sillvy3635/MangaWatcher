import assert from "node:assert/strict";
import { test } from "node:test";
import { chapterRanges, coverUrls, dayKey, groupDay, listNewSeries, sortSeries } from "./src/dailyFeed.mjs";

const item = (over) => ({ site: "thunder", title: "Other", slug: "other", chapter: "1", url: "https://en-thunderscans.com/other-chapter-1", premium: false, at: "2026-12-27T03:00:00+00:00", ...over });

test("days follow Bangkok midnight and invalid dates match nothing", () => {
  assert.equal(dayKey("2026-12-26T16:59:59Z"), "2026-12-26");
  assert.equal(dayKey("2026-12-26T17:00:00Z"), "2026-12-27");
  assert.equal(dayKey("bad"), "");
});

test("chapters collapse into ranges", () => {
  assert.equal(chapterRanges(["488", "486", "487", "490", "109.1"]), "109.1, 486–488, 490");
});

test("groups one day, puts tracked series first and separates paid chapters", () => {
  const items = [
    item({ at: "2026-12-27T05:00:00Z" }),
    item({ title: "Any’s Name", slug: "any", chapter: "4" }),
    item({ site: "qi", title: "By Slug", slug: "by-slug", chapter: "7", premium: true }),
    item({ site: "qi", title: "By Slug", slug: "by-slug", chapter: "5" }),
    item({ title: "Solo [Novel]", slug: "solo-novel" }),
    item({ title: "Yesterday", at: "2026-12-26T16:00:00Z" }),
  ];
  const manga = [{ id: 1, title: "X", aliases: "Foo|Any's Name", tracked: 1 }, { id: 2, title: "Y", aliases: "", tracked: 1 }, { id: 3, title: "Other", aliases: "", tracked: 0 }];
  const sources = [{ manga_id: 2, url: "https://qimanga.com/series/by-slug" }, { manga_id: 2, url: "" }];
  const groups = groupDay(items, "2026-12-27", manga, sources);
  assert.deepEqual(groups.map((g) => [g.title, g.tracked]), [["Any’s Name", true], ["By Slug", true], ["Other", false], ["Solo [Novel]", false]]);
  const qi = groups.find((g) => g.site === "qi");
  assert.deepEqual([qi.free, qi.paid], ["5", "7"]);
  assert.equal(groups.at(-1).novel, true);
});

test("Mgeko entries are grouped and starred by series URL", () => {
  const items = [item({ site: "mgeko", title: "Renamed", slug: "ab12-renamed", chapter: "19.2" })];
  const [group] = groupDay(items, "2026-12-27", [{ id: 1, title: "Z", aliases: "", tracked: 1 }], [{ manga_id: 1, url: "https://www.mgeko.cc/manga/ab12-renamed/" }]);
  assert.deepEqual([group.site, group.free, group.tracked], ["mgeko", "19.2", true]);
});

test("Asura is starred by series URL even after its link code changes", () => {
  const items = [item({ site: "asura", title: "Renamed", slug: "half", chapter: "2", premium: true })];
  const [group] = groupDay(items, "2026-12-27", [{ id: 1, title: "Z", aliases: "", tracked: 1 }], [{ manga_id: 1, url: "https://asurascans.com/comics/half-aaaa1111" }]);
  assert.deepEqual([group.paid, group.tracked], ["2", true]);
});

test("MangaDex is starred by title id with or without a name in the source URL", () => {
  const id = "00000001-0000-4000-8000-000000000000";
  for (const url of [`https://mangadex.org/title/${id}`, `https://mangadex.org/title/${id}/some-name`]) {
    const [group] = groupDay([item({ site: "mangadex", title: "Renamed", slug: id })], "2026-12-27", [{ id: 1, title: "Z", aliases: "", tracked: 1 }], [{ manga_id: 1, url }]);
    assert.equal(group.tracked, true);
  }
});

test("the follow button reflects this site's own source, not a matching title", () => {
  const manga = [{ id: 1, title: "Same", aliases: "", tracked: 1 }, { id: 2, title: "Off", aliases: "", tracked: 0 }];
  const sources = [{ manga_id: 1, url: "https://qimanga.com/series/same", kind: "site_feed", enabled: 1 }, { manga_id: 1, url: "https://asurascans.com/comics/same-6e0e08db", kind: "manual", enabled: 0 },
    { manga_id: 2, url: "https://www.mgeko.cc/manga/off", kind: "daily_list", enabled: 1 }];
  const items = [item({ site: "qi", title: "Same", slug: "same" }), item({ site: "asura", title: "Same", slug: "same" }), item({ site: "mgeko", title: "Off", slug: "off" }), item({ title: "Notice", slug: "notice", chapter: "" })];
  const rows = Object.fromEntries(groupDay(items, "2026-12-27", manga, sources).map((g) => [`${g.site}:${g.slug}`, [g.tracked, g.canFollow, g.following]]));
  assert.deepEqual(rows, { "qi:same": [true, true, true], "asura:same": [true, true, false], "mgeko:off": [false, true, false], "thunder:notice": [false, false, false] });
});

test("new series respect the period, newest first, with tracked and novel flags", () => {
  const items = [item({ title: "Old", at: "2026-12-01T00:00:00Z" }), item({ title: "A [Novel]", at: "2026-12-25T00:00:00Z" }), item({ title: "B", at: "2026-12-26T00:00:00Z" })];
  const rows = listNewSeries(items, Date.parse("2026-12-20T00:00:00Z"), [{ id: 1, title: "B", aliases: "", tracked: 1 }], []);
  assert.deepEqual(rows.map((r) => [r.title, r.tracked, r.novel]), [["B", true, false], ["A [Novel]", false, true]]);
});

test("an empty day groups every valid day into one row per series", () => {
  const items = [item({ chapter: "2", at: "2026-12-27T05:00:00Z" }), item({ chapter: "1", at: "2026-12-26T05:00:00Z" }), item({ title: "Broken", at: "bad" })];
  assert.deepEqual(groupDay(items, "", [], []).map((g) => [g.title, g.free, g.at]), [["Other", "1–2", "2026-12-27T05:00:00Z"]]);
});

test("rows sort by newest, tracked first or title without changing the input", () => {
  const rows = [{ title: "B", tracked: true, at: "2026-12-27T01:00:00Z" }, { title: "C", tracked: false, at: "2026-12-27T03:00:00Z" }, { title: "A", tracked: false, at: "2026-12-27T02:00:00Z" }];
  const names = (order) => sortSeries(rows, order).map((row) => row.title).join("");
  assert.deepEqual([names("latest"), names("tracked"), names("title")], ["CAB", "BCA", "ABC"]);
  assert.equal(rows[0].title, "B");
});

test("new series rows separate free and paid opening chapters", () => {
  const rows = listNewSeries([item({}), item({ title: "Paid", slug: "paid", premium: true })], 0, [], []);
  assert.deepEqual(rows.map((row) => [row.title, row.free, row.paid]), [["Other", "1", ""], ["Paid", "", "1"]]);
});

test("covers prefer the row's own site, then the same title elsewhere", () => {
  const covers = { "asura:solo": "a", "mgeko:solo": "m", "qi:other": "q" };
  assert.deepEqual(coverUrls(covers, ["mgeko"], ["Solo"]), ["m", "a"]);
  assert.deepEqual(coverUrls(covers, ["thunder"], ["Solo [Novel]"]), ["a", "m"]);
  assert.deepEqual(coverUrls(covers, [], ["Missing", "", "Other"]), ["q"]);
  assert.deepEqual(coverUrls(undefined, ["qi"], ["Solo"]), []);
});

test("rows link to the series page, not the chapter", () => {
  const id = "5b925d86-4d0e-4e97-8d7b-ef1e545f3fc7";
  const cases = [
    [{ site: "thunder", slug: "a-b", url: "https://en-thunderscans.com/a-b-chapter-1" }, "https://en-thunderscans.com/comics/a-b/"],
    [{ site: "thunder", slug: "notice", chapter: "", url: "https://en-thunderscans.com/notice" }, "https://en-thunderscans.com/notice"],
    [{ site: "qi", slug: "a-b", url: "https://qimanga.com/series/a-b/chapter-1" }, "https://qimanga.com/series/a-b"],
    [{ site: "mgeko", slug: "a-b", url: "https://www.mgeko.cc/reader/en/a-b-chapter-1-eng-li/" }, "https://www.mgeko.cc/manga/a-b/"],
    [{ site: "asura", slug: "a-b", url: "https://asurascans.com/comics/a-b-c987e2a8/chapter/1" }, "https://asurascans.com/comics/a-b-c987e2a8"],
    [{ site: "mangadex", slug: id, url: "https://mangadex.org/chapter/2b6a3bdb-841d-4219-b3cc-57aa68801ad3" }, `https://mangadex.org/title/${id}`],
  ];
  for (const [over, expected] of cases) {
    assert.equal(groupDay([item(over)], "", [], [])[0].url, expected);
    assert.equal(listNewSeries([item(over)], 0, [], [])[0].url, expected);
  }
});
