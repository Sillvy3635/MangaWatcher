import { useMemo, useState } from "react";
import { RefreshCw } from "lucide-react";
import { cloudMode } from "./api";
import { listNewSeries } from "./dailyFeed.mjs";
import type { OnFollow } from "./FollowButton";
import { useDailyFeed } from "./lib/useDailyFeed";
import { EmptyState, SeriesTable } from "./SeriesTable";
import type { Manga, Source } from "./types";

const shortDate = (value: string) => new Date(value).toLocaleDateString("th-TH", { timeZone: "Asia/Bangkok", day: "numeric", month: "short", year: "2-digit" });

export function NewSeriesPage({ manga, sources, search, onFollow }: { manga: Manga[]; sources: Source[]; search: string; onFollow: OnFollow }) {
  const { feed, error, loading, now, load } = useDailyFeed();
  const [days, setDays] = useState<7 | 30>(30);
  const series = useMemo(() => listNewSeries(feed?.newSeries || [], now - days * 86_400_000, manga, sources), [feed, now, days, manga, sources]);

  if (!cloudMode) return <EmptyState title="ใช้ได้เฉพาะหน้าเว็บออนไลน์" detail="ข้อมูลนี้เก็บโดย GitHub Actions เปิดหน้า MangaWatcher บน GitHub Pages เพื่อดูเรื่องใหม่" />;
  return (
    <section aria-label="เรื่องใหม่">
      {error && <div role="alert" className="alert-error">โหลดเรื่องใหม่ไม่สำเร็จ: {error}</div>}
      {!feed && !error && <p className="section-note" role="status">กำลังโหลด...</p>}
      {feed && <SeriesTable rows={series} covers={feed.covers} search={search} timeLabel="วันที่ลง" when={shortDate} onFollow={onFollow}
        heading={<strong>{series.length.toLocaleString("th-TH")} เรื่องใน {days} วัน</strong>}
        controls={<>
          <span className="segmented" role="group" aria-label="ช่วงเวลา">
            {([7, 30] as const).map((value) => <button key={value} type="button" aria-pressed={days === value} onClick={() => setDays(value)}>{value} วัน</button>)}
          </span>
          <button type="button" className="icon-button" aria-label="รีเฟรช" title="รีเฟรช" disabled={loading} onClick={() => void load()}><RefreshCw size={15} className={loading ? "spin" : ""} /></button>
        </>}
        emptyTitle="ยังไม่พบเรื่องใหม่" emptyDetail="เมื่อเว็บลงตอนแรกของเรื่องใด เรื่องนั้นจะแสดงที่นี่หลังรอบตรวจถัดไป" />}
      {feed && <p className="section-note">กดติดตามเพื่อรับแจ้งเตือนตอนใหม่ของเรื่องนั้นจากเว็บนั้นใน Discord เริ่มจากตอนที่ลงหลังรอบตรวจถัดไป · ดาวหมายถึงเรื่องนี้อยู่ในรายการติดตามแล้ว แม้ติดตามจากเว็บอื่น · Thunder, QiManga, Asura และ MangaDex (ภาษาอังกฤษ) นับเมื่อลงตอน 0 หรือตอน 1 ใน MangaDex อาจเป็นเรื่องเก่าที่มีกลุ่มแปลเริ่มลงใหม่ กดเพื่อเปิดตอนแรก · Mgeko ใช้รายการเรื่องที่เว็บเพิ่งเพิ่ม ซึ่งอาจเป็นเรื่องเก่าที่เพิ่งนำมาลง วันที่เป็นวันอัปเดตตอนโดยประมาณ กดเพื่อเปิดหน้าเรื่อง · เริ่มเก็บข้อมูลปลายเดือนธันวาคม 2569 เรื่องที่เปิดก่อนหน้านั้นอาจไม่ครบ</p>}
    </section>
  );
}
