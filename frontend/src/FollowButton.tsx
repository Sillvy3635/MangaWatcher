import { useState } from "react";
import { Bell, BellRing } from "lucide-react";
import type { DailySite } from "./dailyFeed.mjs";

export type FollowTarget = { site: DailySite; slug: string; title: string; canFollow: boolean; following: boolean };
export type OnFollow = (target: FollowTarget, on: boolean) => Promise<void>;

/** Follow one series on one site; new chapters then go to Discord. */
export function FollowButton({ target, onFollow }: { target: FollowTarget; onFollow: OnFollow }) {
  const [saving, setSaving] = useState(false);
  if (!target.canFollow) return null;
  const { following } = target;
  const press = async () => {
    setSaving(true);
    try { await onFollow(target, !following); } finally { setSaving(false); }
  };
  return (
    <button type="button" className="follow-button" aria-pressed={following} disabled={saving} onClick={() => void press()}
      aria-label={`ติดตาม ${target.title}`} title={following ? "กดเพื่อเลิกติดตาม" : "ติดตามและแจ้งเตือนตอนใหม่ใน Discord"}>
      {following ? <BellRing size={14} aria-hidden="true" /> : <Bell size={14} aria-hidden="true" />}
      {saving ? "กำลังบันทึก" : following ? "ติดตามแล้ว" : "ติดตาม"}
    </button>
  );
}
