import { useEffect, useMemo, useState, type ReactNode } from "react";
import { ArrowDownWideNarrow, BellOff, BellRing, ChevronDown, CircleAlert, Clock, Pencil, Plus, Share2, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cloudMode } from "./api";
import { Cover } from "./Cover";
import { coverUrls, dayKey, sourceKey } from "./dailyFeed.mjs";
import { FollowButton, type OnFollow } from "./FollowButton";
import { useDailyFeed } from "./lib/useDailyFeed";
import { useStored } from "./lib/useStored";
import { EmptyState } from "./SeriesTable";
import type { AppState, Language, Release } from "./types";
import { buildWatchlist, sortWatchlist, type AlertState, type WatchSite } from "./watchlist.mjs";

const PAGE = 30;
const STATES: Record<AlertState, { label: string; icon: typeof BellRing }> = {
  on: { label: cloudMode ? "แจ้งเตือนเปิดอยู่" : "ตรวจอัตโนมัติ", icon: BellRing },
  pending: { label: "รอตรวจรอบแรก", icon: Clock },
  problem: { label: "มีปัญหา", icon: CircleAlert },
  bridge: { label: "แจ้งผ่าน Notifier", icon: Share2 },
  none: { label: cloudMode ? "ไม่มีแจ้งเตือน" : "ไม่ตรวจอัตโนมัติ", icon: BellOff },
};
const format = (value: string | number, options: Intl.DateTimeFormatOptions) => new Date(value).toLocaleString("th-TH", { timeZone: "Asia/Bangkok", ...options });
const dateTime = (value: string | number, now: number) => {
  const day = dayKey(value);
  const label = day === dayKey(now) ? "วันนี้" : day === dayKey(now - 86_400_000) ? "เมื่อวาน" : format(value, { day: "numeric", month: "short", year: "2-digit" });
  return `${label} · ${format(value, { hour: "2-digit", minute: "2-digit" })} น.`;
};

export function WatchlistPage({ data, search, latest, languageBadge, onFollow, onUntrack, onEdit, onAddSource, onDelete }: {
  data: AppState;
  search: string;
  latest: (id: number, lang: Language) => string;
  languageBadge: (lang: Release["lang"]) => ReactNode;
  onFollow: OnFollow;
  onUntrack: (ids: number[]) => Promise<void>;
  onEdit: (id: number) => void;
  onAddSource: (id: number) => void;
  onDelete: (id: number) => void;
}) {
  const { feed } = useDailyFeed();
  const [filter, setFilter] = useState<AlertState | "ALL">("ALL");
  const [order, setOrder] = useStored<"latest" | "title">("mw.watchlist.sort", "latest");
  const [selected, setSelected] = useState<number[]>([]);
  const [limit, setLimit] = useState(PAGE);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 60_000);
    return () => window.clearInterval(timer);
  }, []);
  const rows = useMemo(() => buildWatchlist(data, { cloud: cloudMode, now }), [data, now]);
  const text = search.trim().toLocaleLowerCase();
  const matching = rows.filter((row) => !text || `${row.manga.title} ${row.manga.aliases} ${row.sites.map((site) => site.source.name).join(" ")}`.toLocaleLowerCase().includes(text));
  const active = filter !== "ALL" && !rows.some((row) => row.state === filter) ? "ALL" : filter;
  const filtered = sortWatchlist(active === "ALL" ? matching : matching.filter((row) => row.state === active), order);
  const shown = filtered.slice(0, limit);
  // Bulk actions apply only to rows the user can still see.
  const picked = selected.filter((id) => shown.some((row) => row.manga.id === id));
  const siteReason = ({ source, alert }: WatchSite) => alert.state === "on" ? `ตรวจล่าสุด ${dateTime(source.checked!, now)}` : alert.reason;

  if (!rows.length) return <EmptyState title="ยังไม่มีเรื่องที่ติดตาม" detail={cloudMode ? "กดปุ่มติดตามในหน้าอัปเดตวันนี้ หรือกดเพิ่มเรื่องด้านบน" : "กดเพิ่มเรื่องด้านบน แล้วเลือกติดตาม"} />;
  return (
    <section aria-label="รายการติดตาม">
      <div className="site-tabs" role="group" aria-label="กรองตามสถานะ">
        {(["ALL", "on", "pending", "problem", "bridge", "none"] as const).filter((id) => id === "ALL" || rows.some((row) => row.state === id)).map((id) => (
          <button key={id} type="button" aria-pressed={active === id} onClick={() => { setFilter(id); setLimit(PAGE); }}>
            {id === "ALL" ? "ทั้งหมด" : STATES[id].label}
            <span className="count-pill">{id === "ALL" ? matching.length : matching.filter((row) => row.state === id).length}</span>
          </button>
        ))}
      </div>
      <div className="series-toolbar">
        <div className="watch-select">
          <label><input type="checkbox" checked={shown.length > 0 && picked.length === shown.length} onChange={() => setSelected(picked.length === shown.length ? [] : shown.map((row) => row.manga.id))} />เลือกทั้งหมด</label>
          {picked.length > 0 && <Button variant="outline" onClick={() => void onUntrack(picked).then(() => setSelected([]))}><BellOff size={15} /> เลิกติดตาม ({picked.length})</Button>}
        </div>
        <span className="series-sort">
          <ArrowDownWideNarrow size={15} aria-hidden="true" />
          <select aria-label="เรียงตาม" value={order} onChange={(e) => setOrder(e.target.value as "latest" | "title")}>
            <option value="latest">ตอนล่าสุด</option>
            <option value="title">ชื่อเรื่อง</option>
          </select>
          <ChevronDown size={14} aria-hidden="true" />
        </span>
      </div>
      {!shown.length && <EmptyState title="ไม่มีเรื่องที่ตรงกับตัวกรอง" detail="ลองเปลี่ยนสถานะหรือคำค้นหา" />}
      {shown.length > 0 && <table className="watch-table">
        <thead><tr><th><span className="sr-only">เลือก</span></th><th>ชื่อเรื่อง</th><th>ตอนล่าสุด</th><th>เว็บที่ติดตาม</th><th>แจ้งเตือน</th><th>จัดการ</th></tr></thead>
        <tbody>
          {shown.map(({ manga, sites, latest: release, at, state }) => {
            const { label, icon: Icon } = STATES[state];
            const own = sites.map((site) => sourceKey(site.source.url).split(":")[0]).filter(Boolean);
            return (
              <tr key={manga.id}>
                <td className="watch-check"><input type="checkbox" aria-label={`เลือก ${manga.title}`} checked={picked.includes(manga.id)} onChange={() => setSelected(picked.includes(manga.id) ? picked.filter((id) => id !== manga.id) : [...picked, manga.id])} /></td>
                <td className="watch-title"><div>
                  <Cover site={own[0] || "other"} urls={coverUrls(feed?.covers, own, [manga.title, ...manga.aliases.split("|")].map((name) => name.trim()))} />
                  <div>
                  <strong>{manga.title}</strong>
                  {manga.aliases && <small>{manga.aliases}</small>}
                  <small>{(["RAW", "ENG", "TH"] as const).map((lang) => `${lang} ${latest(manga.id, lang)}`).join(" · ")} · แปลเอง {manga.translated || "—"}</small>
                  </div>
                </div></td>
                <td className="watch-latest">
                  {release ? <>
                    <span><a href={/^https?:/i.test(release.url) ? release.url : undefined} target="_blank" rel="noopener noreferrer">ตอน {release.chapter}</a>{languageBadge(release.lang)}</span>
                    <small>{at ? dateTime(at, now) : "ไม่ทราบเวลา"} · {release.source_name}</small>
                  </> : <small>ยังไม่มีตอนที่บันทึก</small>}
                </td>
                <td className="watch-sites">
                  {sites.length ? <ul>{sites.map((site) => (
                    <li key={site.source.id}>
                      <i className={`site-dot site-${sourceKey(site.source.url).split(":")[0] || "other"}`} aria-hidden="true" />
                      <div><span>{site.source.name}</span><small className={site.alert.state === "problem" ? "is-problem" : ""}>{siteReason(site)}</small></div>
                      {site.target && <FollowButton target={site.target} onFollow={onFollow} />}
                    </li>
                  ))}</ul> : <small>ยังไม่ได้ผูกเว็บไซต์</small>}
                </td>
                <td className="watch-state"><span className={`alert-pill is-${state}`}><Icon size={14} aria-hidden="true" />{label}</span></td>
                <td className="watch-actions"><div>
                  <Button size="icon" variant="outline" aria-label={`แก้ไข ${manga.title}`} title="แก้ไข" onClick={() => onEdit(manga.id)}><Pencil size={15} /></Button>
                  <Button size="icon" variant="outline" aria-label={`เพิ่มเว็บไซต์ให้ ${manga.title}`} title="เพิ่มเว็บไซต์" onClick={() => onAddSource(manga.id)}><Plus size={15} /></Button>
                  <Button size="icon" variant="outline" aria-label={`ลบ ${manga.title}`} title="ลบ" onClick={() => onDelete(manga.id)}><Trash2 size={15} /></Button>
                </div></td>
              </tr>
            );
          })}
        </tbody>
      </table>}
      {filtered.length > limit && <button type="button" className="show-more" onClick={() => setLimit(limit + PAGE)}>แสดงเพิ่มอีก {Math.min(PAGE, filtered.length - limit)} เรื่อง (เหลือ {filtered.length - limit}) <ChevronDown size={15} aria-hidden="true" /></button>}
      <p className="section-note">{cloudMode
        ? "“แจ้งเตือนเปิดอยู่” หมายถึงมีเว็บที่ระบบตรวจได้ตามปกติ และตอนใหม่จะเข้าคิวส่ง Discord หน้านี้ไม่ได้ตรวจว่า Discord รับข้อความแล้ว · กดติดตามที่เว็บซึ่งปิดอยู่เพื่อเริ่มตรวจ โดยไม่แจ้งตอนเก่าย้อนหลัง · ถ้าเลิกติดตามเว็บสุดท้ายที่ตรวจอัตโนมัติ เรื่องนั้นจะออกจากหน้านี้ แต่ยังอยู่ในมังงะทั้งหมด"
        : "การแจ้งเตือน Discord ทำงานเฉพาะเว็บออนไลน์ โหมดในเครื่องแสดงเพียงสถานะการตรวจ"}</p>
    </section>
  );
}
