import { useMemo } from "react";
import { RefreshCw } from "lucide-react";
import { dayKey, groupDay } from "./dailyFeed.mjs";
import type { OnFollow } from "./FollowButton";
import { useDailyFeed } from "./lib/useDailyFeed";
import { SeriesTable } from "./SeriesTable";
import type { Manga, Source } from "./types";

const format = (value: string, options: Intl.DateTimeFormatOptions) => new Date(value).toLocaleString("th-TH", { timeZone: "Asia/Bangkok", ...options });

/** Every series still in the shared feed, across days. */
export function LatestPage({ manga, sources, search, onFollow }: { manga: Manga[]; sources: Source[]; search: string; onFollow: OnFollow }) {
  const { feed, error, loading, now, load } = useDailyFeed();
  const rows = useMemo(() => groupDay(feed?.items || [], "", manga, sources), [feed, manga, sources]);
  const when = (value: string) => {
    const day = dayKey(value);
    const label = day === dayKey(now) ? "วันนี้" : day === dayKey(now - 86_400_000) ? "เมื่อวาน" : format(value, { day: "numeric", month: "short" });
    return `${label} · ${format(value, { hour: "2-digit", minute: "2-digit" })} น.`;
  };
  return (
    <section aria-label="อัปเดตล่าสุดจากทุกเว็บไซต์">
      {error && <div role="alert" className="alert-error">โหลดอัปเดตล่าสุดไม่สำเร็จ: {error}</div>}
      {!feed && !error && <p className="section-note" role="status">กำลังโหลด...</p>}
      {feed && <SeriesTable rows={rows} covers={feed.covers} search={search} timeLabel="เวลาอัปเดต" when={when} onFollow={onFollow}
        heading={<strong>{rows.length.toLocaleString("th-TH")} เรื่อง</strong>}
        controls={<button type="button" className="icon-button" aria-label="รีเฟรช" title="รีเฟรช" disabled={loading} onClick={() => void load()}><RefreshCw size={15} className={loading ? "spin" : ""} /></button>}
        emptyTitle="ยังไม่มีอัปเดตที่เก็บได้" emptyDetail="ระบบตรวจฟีดตามรอบของ GitHub Actions ลองกลับมาดูอีกครั้งภายหลัง" />}
      {feed && <p className="section-note">แสดงตอนที่ระบบยังเก็บไว้: Asura, Mgeko และ MangaDex ย้อนหลังประมาณ 48 ชั่วโมง ส่วน Thunder และ QiManga ประมาณ 3 วัน ประวัติทั้งหมดของเรื่องในคลังอยู่ที่ "ในคลังของฉัน"</p>}
    </section>
  );
}
