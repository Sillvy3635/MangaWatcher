import { useMemo, useState } from "react";
import { Bell, CalendarDays, Layers, PencilLine, RefreshCw } from "lucide-react";
import { cloudMode } from "./api";
import { dayKey, groupDay, SITES, type DailySite } from "./dailyFeed.mjs";
import type { OnFollow } from "./FollowButton";
import { useDailyFeed } from "./lib/useDailyFeed";
import { EmptyState, SeriesTable } from "./SeriesTable";
import type { Manga, Source } from "./types";

const time = (value: string) => `${new Date(value).toLocaleTimeString("th-TH", { timeZone: "Asia/Bangkok", hour: "2-digit", minute: "2-digit" })} น.`;
const dateTime = (value: string) => new Date(value).toLocaleString("th-TH", { timeZone: "Asia/Bangkok", dateStyle: "medium", timeStyle: "short" });
const fullDay = (key: string) => new Date(`${key}T12:00:00Z`).toLocaleDateString("th-TH", { timeZone: "UTC", weekday: "long", day: "numeric", month: "long", year: "numeric" });

export function TodayPage({ manga, sources, queued, search, onFollow }: { manga: Manga[]; sources: Source[]; queued: number; search: string; onFollow: OnFollow }) {
  const { feed, error, loading, now, load } = useDailyFeed();
  const [yesterday, setYesterday] = useState(false);
  const day = dayKey(now - (yesterday ? 86_400_000 : 0));
  const groups = useMemo(() => groupDay(feed?.items || [], day, manga, sources), [feed, day, manga, sources]);
  const partial = feed?.started && dayKey(feed.started) >= day ? feed.started : null;

  if (!cloudMode) return <EmptyState title="ใช้ได้เฉพาะหน้าเว็บออนไลน์" detail="ข้อมูลนี้เก็บโดย GitHub Actions เปิดหน้า MangaWatcher บน GitHub Pages เพื่อดูอัปเดตวันนี้" />;
  const stats = [
    { label: yesterday ? "อัปเดตเมื่อวาน" : "อัปเดตวันนี้", value: feed ? groups.length : "–", unit: "เรื่อง", icon: Layers },
    { label: "ในนั้นที่ติดตาม", value: feed ? groups.filter((group) => group.tracked).length : "–", unit: "เรื่อง", icon: Bell },
    { label: "คิวงานแปล", value: queued, unit: "งาน", icon: PencilLine },
  ];
  return (
    <section aria-label="อัปเดตรายวัน">
      <div className="hero">
        <svg className="hero-art" viewBox="0 0 640 150" preserveAspectRatio="xMaxYMax slice" aria-hidden="true">
          <defs>
            <linearGradient id="hero-sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="#2b1d55" /><stop offset=".6" stopColor="#7a3f8f" /><stop offset="1" stopColor="#e58a7b" /></linearGradient>
          </defs>
          <rect width="640" height="150" fill="url(#hero-sky)" />
          <g fill="#fff"><circle cx="250" cy="24" r="1.2" /><circle cx="330" cy="42" r="1" /><circle cx="395" cy="18" r="1.4" /><circle cx="590" cy="22" r="1.2" /><circle cx="455" cy="52" r="1" /></g>
          <circle cx="510" cy="84" r="30" fill="#ffd9a8" />
          <path d="M0 150v-40l120-24 90 30 90-28 70 26 90-36 80 34 100-30v68H200z" fill="#4a2a6b" />
          <path d="M0 150v-14h26v-16h20v12h30v-22h16v26h34v-12h22v-14h18v24h34v-2h24v-12h18v16h22v-24h16v20h26v-12h20v16h28v-30h14v26h24v-14h22v18h26v-34h6v-8h4v8h6v30h28v-16h20v14h26v-24h18v20h24v-14h22v16h24v20z" fill="#1c1230" />
        </svg>
        <dl>{stats.map((stat) => <div key={stat.label}><dt><stat.icon size={17} aria-hidden="true" />{stat.label}</dt><dd>{stat.value.toLocaleString("th-TH")} <small>{stat.unit}</small></dd></div>)}</dl>
      </div>
      {error && <div role="alert" className="alert-error">โหลดอัปเดตรายวันไม่สำเร็จ: {error}</div>}
      {!feed && !error && <p className="section-note" role="status">กำลังโหลด...</p>}
      {feed && <SeriesTable rows={groups} covers={feed.covers} search={search} timeLabel="เวลาอัปเดต" when={time} onFollow={onFollow}
        heading={<strong className="series-day"><CalendarDays size={16} aria-hidden="true" />{fullDay(day)}</strong>}
        controls={<>
          <span className="segmented" role="group" aria-label="เลือกวัน">
            <button type="button" aria-pressed={!yesterday} onClick={() => setYesterday(false)}>วันนี้</button>
            <button type="button" aria-pressed={yesterday} onClick={() => setYesterday(true)}>เมื่อวาน</button>
          </span>
          <button type="button" className="icon-button" aria-label="รีเฟรช" title="รีเฟรช" disabled={loading} onClick={() => void load()}><RefreshCw size={15} className={loading ? "spin" : ""} /></button>
        </>}
        emptyTitle="ยังไม่มีอัปเดตที่เก็บได้" emptyDetail="ระบบตรวจฟีดตามรอบของ GitHub Actions ลองกลับมาดูอีกครั้งภายหลัง" />}
      {feed && <p className="section-note">
        {"กดติดตามเพื่อรับแจ้งเตือนตอนใหม่ของเรื่องนั้นจากเว็บนั้นใน Discord เริ่มจากตอนที่ลงหลังรอบตรวจถัดไป · ดาวหมายถึงเรื่องนี้อยู่ในรายการติดตามแล้ว แม้ติดตามจากเว็บอื่น · "}
        {(Object.keys(SITES) as DailySite[]).map((id) => `${SITES[id]} ตรวจล่าสุด ${feed.checked[id] ? dateTime(feed.checked[id]) : "ยังไม่เคย"}`).join(" · ")}
        {partial && ` · เริ่มเก็บข้อมูลเมื่อ ${dateTime(partial)} ตอนก่อนหน้านั้นจึงไม่แสดง`}
        {" · วันนับตามเวลาที่เว็บลงในเขตเวลาไทย ข้อมูลจาก RSS สาธารณะและ MangaDex API (เฉพาะตอนภาษาอังกฤษ) ส่วน Asura และ Mgeko อ่านจากหน้ารายการของเว็บ โดย Mgeko แสดงเฉพาะตอนล่าสุดของแต่ละเรื่องและเวลาโดยประมาณ"}
      </p>}
    </section>
  );
}
