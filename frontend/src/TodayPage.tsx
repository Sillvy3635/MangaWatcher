import { useCallback, useEffect, useMemo, useState } from "react";
import { CircleHelp, ExternalLink, Lock, RefreshCw, Search, Star } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { api, cloudMode } from "./api";
import { dayKey, groupDay, SITES, type DailyFeed, type DailySite } from "./dailyFeed.mjs";
import { FollowButton, type OnFollow } from "./FollowButton";
import type { Manga, Source } from "./types";

const time = (value: string) => new Date(value).toLocaleTimeString("th-TH", { timeZone: "Asia/Bangkok", hour: "2-digit", minute: "2-digit" });
const dateTime = (value: string) => new Date(value).toLocaleString("th-TH", { timeZone: "Asia/Bangkok", dateStyle: "medium", timeStyle: "short" });
const fullDay = (key: string) => new Date(`${key}T12:00:00Z`).toLocaleDateString("th-TH", { timeZone: "UTC", weekday: "long", day: "numeric", month: "long", year: "numeric" });

export function TodayPage({ manga, sources, onFollow }: { manga: Manga[]; sources: Source[]; onFollow: OnFollow }) {
  const [feed, setFeed] = useState<DailyFeed | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(cloudMode);
  const [now, setNow] = useState(() => Date.now());
  const [yesterday, setYesterday] = useState(false);
  const [site, setSite] = useState<DailySite | "ALL">("ALL");
  const [trackedOnly, setTrackedOnly] = useState(false);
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
    const timer = window.setInterval(() => void load(), 5 * 60_000);
    return () => { window.clearTimeout(initial); window.clearInterval(timer); };
  }, [load]);

  const day = dayKey(now - (yesterday ? 86_400_000 : 0));
  const groups = useMemo(() => groupDay(feed?.items || [], day, manga, sources), [feed, day, manga, sources]);
  const text = query.trim().toLocaleLowerCase();
  const shown = groups.filter((group) => (site === "ALL" || group.site === site) && (!trackedOnly || group.tracked)
    && (!hideNovels || !group.novel) && (!text || group.title.toLocaleLowerCase().includes(text)));
  const partial = feed?.started && dayKey(feed.started) >= day ? feed.started : null;
  const empty = (title: string, detail: string) => <div className="empty-state"><CircleHelp size={22} /><strong>{title}</strong><p>{detail}</p></div>;

  if (!cloudMode) return empty("ใช้ได้เฉพาะหน้าเว็บออนไลน์", "ข้อมูลนี้เก็บโดย GitHub Actions เปิดหน้า MangaWatcher บน GitHub Pages เพื่อดูอัปเดตวันนี้");
  return (
    <section aria-label="อัปเดตรายวัน">
      <div className="calendar-toolbar">
        <div className="calendar-title"><div><strong>{fullDay(day)}</strong><span>{groups.length} เรื่อง · ติดตาม {groups.filter((group) => group.tracked).length} เรื่อง</span></div></div>
        <div className="calendar-controls">
          <Button size="sm" variant={yesterday ? "outline" : "default"} aria-pressed={!yesterday} onClick={() => setYesterday(false)}>วันนี้</Button>
          <Button size="sm" variant={yesterday ? "default" : "outline"} aria-pressed={yesterday} onClick={() => setYesterday(true)}>เมื่อวาน</Button>
          <Button size="sm" variant="outline" disabled={loading} onClick={() => void load()}><RefreshCw size={14} className={loading ? "spin" : ""} /> รีเฟรช</Button>
        </div>
      </div>
      <div className="calendar-filters">
        <div className="calendar-legend" aria-label="กรองตามเว็บไซต์">
          {(["ALL", "thunder", "qi", "mgeko", "asura", "mangadex"] as const).map((id) => <button key={id} type="button" className={`calendar-legend-item ${site === id ? "is-active" : ""}`} aria-pressed={site === id} onClick={() => setSite(id)}>{id === "ALL" ? "ทุกเว็บ" : SITES[id]}</button>)}
        </div>
        <div className="calendar-filter-actions">
          <label className="calendar-tracked"><input type="checkbox" checked={trackedOnly} onChange={(e) => setTrackedOnly(e.target.checked)} />เฉพาะที่ติดตาม</label>
          <label className="calendar-tracked"><input type="checkbox" checked={hideNovels} onChange={(e) => setHideNovels(e.target.checked)} />ซ่อนนิยาย</label>
          <div className="calendar-search"><Search size={14} /><Input aria-label="ค้นหาชื่อเรื่อง" placeholder="ค้นหาชื่อเรื่อง" value={query} onChange={(e) => setQuery(e.target.value)} /></div>
        </div>
      </div>
      {error && <div role="alert" className="alert-error">โหลดอัปเดตรายวันไม่สำเร็จ: {error}</div>}
      {!feed && !error && <p className="section-note" role="status">กำลังโหลด...</p>}
      {feed && !shown.length && (groups.length
        ? empty("ไม่มีเรื่องที่ตรงกับตัวกรอง", "ลองเปลี่ยนเว็บไซต์ คำค้นหา หรือตัวเลือกด้านบน")
        : empty("ยังไม่มีอัปเดตที่เก็บได้", "ระบบตรวจฟีดตามรอบของ GitHub Actions ลองกลับมาดูอีกครั้งภายหลัง"))}
      {(Object.keys(SITES) as DailySite[]).map((id) => {
        const rows = shown.filter((group) => group.site === id);
        return rows.length > 0 && <div className="section today-site" key={id}>
          <div className="section-heading"><h2>{SITES[id]}</h2><span className="today-count">{rows.length} เรื่อง</span></div>
          <ul className="today-list">
            {rows.map((group) => <li key={group.key} className={group.tracked ? "is-tracked" : ""}>
              <a href={group.url} target="_blank" rel="noopener noreferrer">
                <span className="today-title">{group.tracked && <Star size={14} role="img" aria-label="ติดตาม" />}<span>{group.title}</span></span>
                <span className="today-meta">
                  {group.free && <span>ตอน {group.free}</span>}
                  {group.paid && <span className="today-paid"><Lock size={11} role="img" aria-label="ตอนเสียเงิน" /> {group.free ? "" : "ตอน "}{group.paid}</span>}
                  <time dateTime={group.at}>{time(group.at)} น.</time>
                  <ExternalLink size={12} aria-hidden="true" />
                </span>
              </a>
              <FollowButton target={group} onFollow={onFollow} />
            </li>)}
          </ul>
        </div>;
      })}
      {feed && <p className="section-note">
        {"กดติดตามเพื่อรับแจ้งเตือนตอนใหม่ของเรื่องนั้นจากเว็บนั้นใน Discord เริ่มจากตอนที่ลงหลังรอบตรวจถัดไป · "}
        {(Object.keys(SITES) as DailySite[]).map((id) => `${SITES[id]} ตรวจล่าสุด ${feed.checked[id] ? dateTime(feed.checked[id]) : "ยังไม่เคย"}`).join(" · ")}
        {partial && ` · เริ่มเก็บข้อมูลเมื่อ ${dateTime(partial)} ตอนก่อนหน้านั้นจึงไม่แสดง`}
        {" · วันนับตามเวลาที่เว็บลงในเขตเวลาไทย ข้อมูลจาก RSS สาธารณะและ MangaDex API (เฉพาะตอนภาษาอังกฤษ) ส่วน Asura และ Mgeko อ่านจากหน้ารายการของเว็บ โดย Mgeko แสดงเฉพาะตอนล่าสุดของแต่ละเรื่องและเวลาโดยประมาณ"}
      </p>}
    </section>
  );
}
