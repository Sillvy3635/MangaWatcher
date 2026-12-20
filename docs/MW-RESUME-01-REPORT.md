# MW-RESUME-01 — Staging Validation Report

**Mission verdict: STAGING PASS — PRODUCTION PENDING**

**Release verdict: ส่งให้เจ้าของตรวจรับก่อน deploy**

## Acceptance gates
| Gate | รายการ | ผล |
|---|---|---|
| G1 | อ่าน snapshot Notifier แบบ read-only ณ commit เดียว | PASS (mock) |
| G2 | เปรียบเทียบสำเนาข้อมูลจริง 17 active sources | PASS (17/17) |
| G3 | รักษาประวัติ release ใน snapshot 25 รายการ | PASS (25 ก่อน/25 หลัง) |
| G4 | ตอนใหม่ bridge เพิ่มครั้งเดียว ไม่สร้าง Discord outbox | PASS (mock) |
| G5 | รายการเก่า/URL ไม่ตรง/ไม่มี Secret ไม่เขียนทับประวัติ | PASS (mock) |
| G6 | เพิ่มจาก URL แบบ atomic และไม่เพิ่มเรื่องซ้ำ | PASS (model/UI mock) |
| G7 | Python unittest | PASS (61/61) |
| G8 | Cloud Node tests | PASS (8/8) |
| G9 | Frontend auth tests | PASS (2/2) |
| G10 | TypeScript + Vite build (local และ Pages mock), lint, legacy JS syntax | PASS |
| G11 | Browser UI smoke | PASS (fixture; quick-add, เปลี่ยน source Kakao เป็น bridge, เก็บ release และ translation task, ไม่พบ browser JS error) |
| G12 | Production GitHub/API/OAuth, Discord และตอนใหม่จริง | PENDING |
| G13 | Automatic URL Recovery | PARTIAL: เสนอ candidate URL ให้ตรวจสอบ; ไม่เปลี่ยน URL อัตโนมัติ |

## ขอบเขต
Notifier Bridge ไม่เรียกเว็บต้นทางและ ไม่ส่ง Discord ใหม่; ใช้ Manga Notifier เดิมเป็น producer ของ metadata และการแจ้งเตือน จึงไม่ใช่การย้าย scraper หรือทดแทน Notifier ทั้งหมด. ข้อมูลสำเนาที่ใช้ตรวจมีสถานะจากไฟล์ผู้ใช้ที่ให้มา ไม่ใช่ข้อมูลสด. Snapshot จริงถูกโหลดในหน่วยความจำเพื่อทดสอบ โดยไม่เขียนกลับ.

หน้า Cloud เพิ่มจาก URL รองรับการเลือก native adapter ENG สำหรับ MangaDex/Thunder/QiManga; ยังต้องยืนยันชื่อเรื่อง, ไม่ดึงชื่อหรือรูปปกโดยอัตโนมัติ. เว็บอื่นถูกบันทึกเป็น manual/disabled. ไม่มีการ commit, push, deploy, ตั้ง Secret, แก้ค่า Watchlist หรือเปิด Asura/OTL.

## สิ่งที่ส่งมอบ
Source-only overlay: แตก ZIP แล้วนำไฟล์ภายใน MangaWatcher ไปแทนไฟล์ใน checkout ของ repository **โค้ด** เดิมบน branch ทดสอบ (ไม่ลบโฟลเดอร์เดิม; ห้าม overwrite data/ หรือ private repository). ไม่มี .git, node_modules, dist, SQLite, private JSON หรือค่าจริงของ Secret. อ่าน MW-RESUME-01.md ก่อนดำเนินการ.

ข้อจำกัด Browser: เบราว์เซอร์ระบบไม่พร้อม จึงใช้ Chromium headless สำรองใน staging; smoke test ผ่านหลังแก้ selector ภายใน test ให้เลือก modal โดยตรง. ยังไม่ได้ตรวจ Android/iPhone หรือ UI ที่ deploy จริง.
