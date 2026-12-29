import assert from "node:assert/strict";
import { test } from "node:test";
import { buildWatchlist, sortWatchlist, sourceAlert } from "./src/watchlist.mjs";

const now = Date.parse("2026-12-29T12:00:00Z");
const cloud = { cloud: true, now };
const source = (over) => ({ id: 1, manga_id: 1, name: "QiManga", url: "https://qimanga.com/series/a", kind: "site_feed", lang: "ENG", interval: 60, enabled: 1, checked: "2026-12-29T11:00:00Z", next_due: "2026-12-29T12:00:00Z", status: "ปกติ", ...over });
const manga = (id, over) => ({ id, title: `M${id}`, aliases: "", translated: "", tracked: 1, ...over });

test("a source alerts only when it is enabled, automatic, checked and healthy", () => {
  const state = (over, options = cloud) => sourceAlert(source(over), [], options).state;
  assert.equal(state({}), "on");
  assert.equal(state({ status: "รอตอนใหม่ใน RSS" }), "on");
  assert.equal(state({ checked: null, next_due: null }), "pending");
  assert.equal(state({ status: "ผิดพลาด" }), "problem");
  assert.equal(state({ enabled: 0 }), "none");
  assert.equal(state({ kind: "manual" }), "none");
  assert.equal(state({ kind: "notifier" }), "bridge");
  assert.equal(state({ kind: "daily_list" }, { cloud: false, now }), "none");
});

test("a late check is a problem only after six hours, and only online", () => {
  const at = (next_due, options = cloud) => sourceAlert(source({ next_due }), [], options).state;
  assert.equal(at("2026-12-29T06:30:00Z"), "on");
  assert.equal(at("2026-12-29T05:00:00Z"), "problem");
  assert.equal(at("2026-12-29T05:00:00Z", { cloud: false, now }), "on");
});

test("a failed check explains itself with the newest error log of that source", () => {
  const logs = [{ id: 1, source_id: 1, status: "ผิดพลาด", message: "old" }, { id: 3, source_id: 1, status: "ผิดพลาด", message: "HTTP 403" }, { id: 4, source_id: 2, status: "ผิดพลาด", message: "other" }];
  assert.equal(sourceAlert(source({ status: "ผิดพลาด" }), logs, cloud).reason, "HTTP 403");
});

test("rows keep tracked series only and put problems above healthy sources", () => {
  const rows = buildWatchlist({
    manga: [manga(1), manga(2), manga(3, { tracked: 0 }), manga(4)],
    sources: [source({}), source({ id: 2, status: "ผิดพลาด", url: "https://asurascans.com/comics/a-1a2b3c4d", kind: "daily_list" }), source({ id: 3, manga_id: 2, kind: "manual", enabled: 0 }), source({ id: 4, manga_id: 3 })],
    releases: [], logs: [],
  }, cloud);
  assert.deepEqual(rows.map((row) => [row.manga.id, row.state]), [[1, "problem"], [2, "none"], [4, "none"]]);
  assert.deepEqual(rows[0].sites.find((site) => site.source.id === 2).target, { site: "asura", slug: "a", title: "M1", canFollow: true, following: true });
  assert.equal(rows[1].sites[0].target.following, false);
});

test("only the shared sites get a follow button, never bridged or local sources", () => {
  const target = (over, options = cloud) => buildWatchlist({ manga: [manga(1)], sources: [source(over)], releases: [], logs: [] }, options)[0].sites[0].target;
  assert.ok(target({}));
  assert.equal(target({ kind: "notifier" }), null);
  assert.equal(target({ kind: "rss", url: "https://example.com/feed" }), null);
  assert.equal(target({}, { cloud: false, now }), null);
});

test("the latest chapter uses the publication time and drives the order", () => {
  const release = (id, manga_id, chapter, published, detected) => ({ id, manga_id, chapter, published, detected });
  const rows = buildWatchlist({
    manga: [manga(1, { title: "B" }), manga(2, { title: "C" }), manga(3, { title: "A" })], sources: [], logs: [],
    releases: [release(1, 1, "9", "2026-12-20T00:00:00Z", "2026-12-29T00:00:00Z"), release(2, 1, "10", "2026-12-20T00:00:00Z", "2026-12-28T00:00:00Z"), release(3, 2, "5", null, "2026-12-25T00:00:00Z")],
  }, cloud);
  assert.equal(rows[0].latest.chapter, "10");
  assert.equal(sortWatchlist(rows, "latest").map((row) => row.manga.title).join(""), "CBA");
  assert.equal(sortWatchlist(rows, "title").map((row) => row.manga.title).join(""), "ABC");
});
