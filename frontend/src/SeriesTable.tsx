import { useState, type ReactNode } from "react";
import { ArrowDownWideNarrow, ChevronDown, CircleHelp, Globe, LayoutGrid, List, Lock, Star } from "lucide-react";
import { Cover } from "./Cover";
import { coverUrls, SITES, sortSeries, type DailySite, type SeriesRow, type SeriesSort } from "./dailyFeed.mjs";
import { FollowButton, type OnFollow } from "./FollowButton";
import { useStored } from "./lib/useStored";

const SITE_ORDER = ["asura", "thunder", "qi", "mgeko", "mangadex"] as const;
const PAGE = 30;

export function EmptyState({ title, detail }: { title: string; detail: string }) {
  return <div className="empty-state"><CircleHelp size={22} /><strong>{title}</strong><p>{detail}</p></div>;
}

function Chapters({ row }: { row: SeriesRow }) {
  if (!row.free && !row.paid) return <span className="muted">—</span>;
  return (
    <span className="series-chapters">
      {row.free && <span>ตอน {row.free}</span>}
      {row.paid && <span className="series-paid"><Lock size={12} role="img" aria-label="ตอนเสียเงิน" />{row.free ? "" : "ตอน "}{row.paid}</span>}
    </span>
  );
}
const SiteName = ({ site }: { site: DailySite }) => <span className="series-site"><i className={`site-dot site-${site}`} aria-hidden="true" />{SITES[site]}</span>;

// Tracked by title or source; the follow button shows only this site's own alerts.
const Title = ({ row }: { row: SeriesRow }) => <>{row.tracked && <Star className="tracked-star" size={14} role="img" aria-label="อยู่ในรายการติดตาม" />}{row.title}</>;

/** Shared list of the Today, Latest and New series pages: site tabs, filters, sorting, table or cards. */
export function SeriesTable({ rows, covers, search, heading, controls, timeLabel, when, emptyTitle, emptyDetail, onFollow }: {
  rows: SeriesRow[];
  covers?: Record<string, string>;
  search: string;
  heading: ReactNode;
  controls?: ReactNode;
  timeLabel: string;
  when: (value: string) => string;
  emptyTitle: string;
  emptyDetail: string;
  onFollow: OnFollow;
}) {
  const [site, setSite] = useState<DailySite | "ALL">("ALL");
  const [trackedOnly, setTrackedOnly] = useState(false);
  const [hideNovels, setHideNovels] = useStored("mw.series.hideNovels", false);
  const [sort, setSort] = useStored<SeriesSort>("mw.series.sort", "latest");
  const [view, setView] = useStored<"table" | "cards">("mw.series.view", "table");
  const [limit, setLimit] = useState(PAGE);

  const text = search.trim().toLocaleLowerCase();
  const matching = rows.filter((row) => (!trackedOnly || row.tracked) && (!hideNovels || !row.novel) && (!text || row.title.toLocaleLowerCase().includes(text)));
  const filtered = sortSeries(site === "ALL" ? matching : matching.filter((row) => row.site === site), sort);
  const shown = filtered.slice(0, limit);
  const cover = (row: SeriesRow) => <Cover site={row.site} urls={coverUrls(covers, [row.site], [row.title])} />;
  const link = (row: SeriesRow) => ({ href: row.url, target: "_blank", rel: "noopener noreferrer" });

  return (
    <>
      <div className="site-tabs" role="group" aria-label="กรองตามเว็บไซต์">
        {(["ALL", ...SITE_ORDER] as const).map((id) => (
          <button key={id} type="button" aria-pressed={site === id} onClick={() => { setSite(id); setLimit(PAGE); }}>
            {id === "ALL" ? "ทุกเว็บไซต์" : SITES[id]}
            <span className="count-pill">{id === "ALL" ? matching.length : matching.filter((row) => row.site === id).length}</span>
          </button>
        ))}
      </div>
      <div className="series-toolbar">
        <div className="series-heading">{heading}{controls}</div>
        <div className="series-filters">
          <label><input type="checkbox" checked={trackedOnly} onChange={(e) => setTrackedOnly(e.target.checked)} />เฉพาะที่ติดตาม</label>
          <label><input type="checkbox" checked={hideNovels} onChange={(e) => setHideNovels(e.target.checked)} />ซ่อนนิยาย</label>
          <span className="series-sort">
            <ArrowDownWideNarrow size={15} aria-hidden="true" />
            <select aria-label="เรียงตาม" value={sort} onChange={(e) => setSort(e.target.value as SeriesSort)}>
              <option value="latest">ล่าสุด</option>
              <option value="tracked">ที่ติดตามก่อน</option>
              <option value="title">ชื่อเรื่อง</option>
            </select>
            <ChevronDown size={14} aria-hidden="true" />
          </span>
          <span className="segmented" role="group" aria-label="รูปแบบการแสดง">
            <button type="button" aria-label="แบบตาราง" title="แบบตาราง" aria-pressed={view === "table"} onClick={() => setView("table")}><List size={16} /></button>
            <button type="button" aria-label="แบบการ์ด" title="แบบการ์ด" aria-pressed={view === "cards"} onClick={() => setView("cards")}><LayoutGrid size={16} /></button>
          </span>
        </div>
      </div>
      {!shown.length && (rows.length
        ? <EmptyState title="ไม่มีเรื่องที่ตรงกับตัวกรอง" detail="ลองเปลี่ยนเว็บไซต์ คำค้นหา หรือตัวเลือกด้านบน" />
        : <EmptyState title={emptyTitle} detail={emptyDetail} />)}
      {shown.length > 0 && view === "table" && (
        <table className="series-table">
          <thead><tr><th>ชื่อเรื่อง</th><th>เว็บไซต์</th><th>ตอนล่าสุด</th><th>{timeLabel}</th><th>ติดตาม</th></tr></thead>
          <tbody>
            {shown.map((row) => (
              <tr key={row.key}>
                <td className="cell-title"><div>{cover(row)}<a {...link(row)}><Title row={row} /></a></div></td>
                <td className="cell-site"><div><SiteName site={row.site} /><a className="open-link" {...link(row)} aria-label={`เปิดเว็บ ${row.title}`}><Globe size={14} aria-hidden="true" />เปิดเว็บ</a></div></td>
                <td className="cell-chapter"><Chapters row={row} /></td>
                <td className="cell-time"><time dateTime={row.at}>{when(row.at)}</time></td>
                <td className="cell-follow"><FollowButton target={row} onFollow={onFollow} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {shown.length > 0 && view === "cards" && (
        <ul className="series-cards">
          {shown.map((row) => (
            <li key={row.key}>
              {cover(row)}
              <a className="card-title" {...link(row)}><Title row={row} /></a>
              <SiteName site={row.site} />
              <div className="card-meta"><Chapters row={row} /><time dateTime={row.at}>{when(row.at)}</time></div>
              <FollowButton target={row} onFollow={onFollow} />
            </li>
          ))}
        </ul>
      )}
      {filtered.length > limit && (
        <button type="button" className="show-more" onClick={() => setLimit(limit + PAGE)}>
          แสดงเพิ่มอีก {Math.min(PAGE, filtered.length - limit)} เรื่อง (เหลือ {filtered.length - limit}) <ChevronDown size={15} aria-hidden="true" />
        </button>
      )}
    </>
  );
}
