import { useCallback, useEffect, useMemo, useState } from "react";
import { CircleHelp, ExternalLink, RefreshCw, Search, Star } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, cloudMode } from "./api";
import { listNewSeries, SITES, type DailyFeed, type DailySite } from "./dailyFeed.mjs";
import { FollowButton, type OnFollow } from "./FollowButton";
import type { Manga, Source } from "./types";

const shortDate = (value: string) => new Date(value).toLocaleDateString("th-TH", { timeZone: "Asia/Bangkok", day: "numeric", month: "short", year: "2-digit" });

export function NewSeriesPage({ manga, sources, onFollow }: { manga: Manga[]; sources: Source[]; onFollow: OnFollow }) {
  const [feed, setFeed] = useState<DailyFeed | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(cloudMode);
  const [now, setNow] = useState(() => Date.now());
  const [days, setDays] = useState<7 | 30>(30);
  const [site, setSite] = useState<DailySite | "ALL">("ALL");
  const [hideNovels, setHideNovels] = useState(false);
  const [query, setQuery] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setFeed(await api<DailyFeed>("daily"));
      setError("");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setNow(Date.now());
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    if (!cloudMode) return;
    const initial = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(initial);
  }, [load]);

  const series = useMemo(() => listNewSeries(feed?.newSeries || [], now - days * 86_400_000, manga, sources), [feed, now, days, manga, sources]);
  const text = query.trim().toLocaleLowerCase();
  const shown = series.filter((row) => (site === "ALL" || row.site === site) && (!hideNovels || !row.novel)
    && (!text || row.title.toLocaleLowerCase().includes(text)));
  const empty = (title: string, detail: string) => <div className="empty-state"><CircleHelp size={22} /><strong>{title}</strong><p>{detail}</p></div>;

  if (!cloudMode) return empty("ใช้ได้เฉพาะหน้าเว็บออนไลน์", "ข้อมูลนี้เก็บโดย GitHub Actions เปิดหน้า MangaWatcher บน GitHub Pages เพื่อดูเรื่องใหม่");
  return (
    <section aria-label="เรื่องใหม่">
      <div className="calendar-toolbar">
        <div className="calendar-title"><div><strong>เริ่มลงใน {days} วันที่ผ่านมา</strong><span>{series.length} เรื่อง</span></div></div>
        <div className="calendar-controls">
          {([7, 30] as const).map((value) => <Button key={value} size="sm" variant={days === value ? "default" : "outline"} aria-pressed={days === value} onClick={() => setDays(value)}>{value} วัน</Button>)}
          <Button size="sm" variant="outline" disabled={loading} onClick={() => void load()}><RefreshCw size={14} className={loading ? "spin" : ""} /> รีเฟรช</Button>
        </div>
      </div>
      <div className="calendar-filters">
        <div className="calendar-legend" aria-label="กรองตามเว็บไซต์">
          {(["ALL", "thunder", "qi", "mgeko", "asura", "mangadex"] as const).map((id) => <button key={id} type="button" className={`calendar-legend-item ${site === id ? "is-active" : ""}`} aria-pressed={site === id} onClick={() => setSite(id)}>{id === "ALL" ? "ทุกเว็บ" : SITES[id]}</button>)}
        </div>
        <div className="calendar-filter-actions">
          <label className="calendar-tracked"><input type="checkbox" checked={hideNovels} onChange={(e) => setHideNovels(e.target.checked)} />ซ่อนนิยาย</label>
          <div className="calendar-search"><Search size={14} /><Input aria-label="ค้นหาชื่อเรื่อง" placeholder="ค้นหาชื่อเรื่อง" value={query} onChange={(e) => setQuery(e.target.value)} /></div>
        </div>
      </div>
      {error && <div role="alert" className="alert-error">โหลดเรื่องใหม่ไม่สำเร็จ: {error}</div>}
      {!feed && !error && <p className="section-note" role="status">กำลังโหลด...</p>}
      {feed && !shown.length && (series.length
        ? empty("ไม่มีเรื่องที่ตรงกับตัวกรอง", "ลองเปลี่ยนเว็บไซต์ คำค้นหา หรือตัวเลือกด้านบน")
        : empty("ยังไม่พบเรื่องใหม่", "เมื่อเว็บลงตอนแรกของเรื่องใด เรื่องนั้นจะแสดงที่นี่หลังรอบตรวจถัดไป"))}
      {shown.length > 0 && <ul className="today-list today-site">
        {shown.map((row) => <li key={row.key} className={row.tracked ? "is-tracked" : ""}>
          <a href={row.url} target="_blank" rel="noopener noreferrer">
            <span className="today-title">{row.tracked && <Star size={14} role="img" aria-label="ติดตาม" />}<span>{row.title}</span></span>
            <span className="today-meta"><span>{SITES[row.site]}</span><time dateTime={row.at}>{shortDate(row.at)}</time><ExternalLink size={12} aria-hidden="true" /></span>
          </a>
          <FollowButton target={row} onFollow={onFollow} />
        </li>)}
      </ul>}
      {feed && <p className="section-note">กดติดตามเพื่อรับแจ้งเตือนตอนใหม่ของเรื่องนั้นจากเว็บนั้นใน Discord เริ่มจากตอนที่ลงหลังรอบตรวจถัดไป · Thunder, QiManga, Asura และ MangaDex (ภาษาอังกฤษ) นับเมื่อลงตอน 0 หรือตอน 1 ใน MangaDex อาจเป็นเรื่องเก่าที่มีกลุ่มแปลเริ่มลงใหม่ กดเพื่อเปิดตอนแรก · Mgeko ใช้รายการเรื่องที่เว็บเพิ่งเพิ่ม ซึ่งอาจเป็นเรื่องเก่าที่เพิ่งนำมาลง วันที่เป็นวันอัปเดตตอนโดยประมาณ กดเพื่อเปิดหน้าเรื่อง · เริ่มเก็บข้อมูลปลายเดือนธันวาคม 2569 เรื่องที่เปิดก่อนหน้านั้นอาจไม่ครบ</p>}
    </section>
  );
}
