import { useEffect, useRef, useState } from "react";
import { BookOpen } from "lucide-react";
import { fetchCover } from "./api";

const PROXIED = "https://uploads.mangadex.org/covers/";

/** MangaDex forbids hotlinking, so its thumbnails come through the owner's API once they are near the screen. */
function ProxiedImage({ url, onError }: { url: string; onError: () => void }) {
  const holder = useRef<HTMLSpanElement>(null);
  const [near, setNear] = useState(false);
  const [src, setSrc] = useState("");
  useEffect(() => {
    if (!holder.current) return;
    const observer = new IntersectionObserver((entries) => { if (entries.some((entry) => entry.isIntersecting)) setNear(true); }, { rootMargin: "200px" });
    observer.observe(holder.current);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    if (!near) return;
    let active = true;
    fetchCover(url.slice(PROXIED.length)).then((value) => { if (active) setSrc(value); }, () => { if (active) onError(); });
    return () => { active = false; };
  }, [near, url, onError]);
  return src ? <img src={src} alt="" decoding="async" onError={onError} /> : <span ref={holder} className="cover-wait"><BookOpen size={18} /></span>;
}

function CoverImage({ urls }: { urls: string[] }) {
  const [index, setIndex] = useState(0);
  const [next] = useState(() => () => setIndex((value) => value + 1));
  const url = urls[index];
  if (!url) return <BookOpen size={18} />;
  if (url.startsWith(PROXIED)) return <ProxiedImage key={url} url={url} onError={next} />;
  return <img key={url} src={url} alt="" loading="lazy" decoding="async" referrerPolicy="no-referrer" onError={next} />;
}

/** Series cover; tries each link in turn and ends with an icon in the site's colour. */
export function Cover({ urls, site }: { urls: string[]; site: string }) {
  return <span className={`series-cover site-${site}`} aria-hidden="true"><CoverImage key={urls.join()} urls={urls} /></span>;
}
