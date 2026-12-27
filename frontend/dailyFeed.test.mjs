import assert from "node:assert/strict";
import { test } from "node:test";
import { chapterRanges, dayKey, groupDay, listNewSeries } from "./src/dailyFeed.mjs";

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

test("new series respect the period, newest first, with tracked and novel flags", () => {
  const items = [item({ title: "Old", at: "2026-12-01T00:00:00Z" }), item({ title: "A [Novel]", at: "2026-12-25T00:00:00Z" }), item({ title: "B", at: "2026-12-26T00:00:00Z" })];
  const rows = listNewSeries(items, Date.parse("2026-12-20T00:00:00Z"), [{ id: 1, title: "B", aliases: "", tracked: 1 }], []);
  assert.deepEqual(rows.map((r) => [r.title, r.tracked, r.novel]), [["B", true, false], ["A [Novel]", false, true]]);
});
