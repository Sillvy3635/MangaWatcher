# MangaWatcher — เว็บติดตามมังงะส่วนตัว

MangaWatcher รวม metadata ตอนใหม่ของ Manga, Manhwa และ Manhua จากแหล่งที่ผู้ใช้เพิ่มเอง เปรียบเทียบ RAW / ENG / TH และจัดคิวงานแปล UI ภาษาไทยแบบ dark admin dashboard ใช้ React/TypeScript/Vite ส่วน backend local ใช้ Python 3.10+ และ SQLite ในเครื่อง โค้ด production เตรียม GitHub Pages + Netlify Functions + GitHub private JSON และ Actions แล้ว ดูขั้นตอนจริงใน [DEPLOYMENT.md](DEPLOYMENT.md) ไม่มีข้อมูลตัวอย่างปะปนกับข้อมูลจริง

หน้าออนไลน์จำการเข้าสู่ระบบ GitHub บนอุปกรณ์เดิมได้นานสูงสุด 14 วันหลัง login โดยเก็บเฉพาะ signed app session ใน browser; กด **ออกจากระบบ** เพื่อลบ session จากอุปกรณ์นี้ หากใช้โหมดไม่ระบุตัวตนหรือล้างข้อมูลเว็บไซต์ ต้อง login ใหม่ GitHub access token ไม่ถูกเก็บใน frontend

ข้อมูลจาก private `manga-notifier` branch `main` ถูกย้ายรายการติดตามปัจจุบันและประวัติ Asura 6 เรื่องเข้า private `MangaWatcher-Data` โดยปิดการตรวจอัตโนมัติของเว็บต้นทางที่ยังไม่มี Adapter ที่ยืนยันแล้ว รายการ Asura เป็นข้อมูลบันทึกเก่า แสดงใน **มังงะทั้งหมด**; มีหนึ่งเรื่องที่เปิดติดตามผ่าน MangaDex ENG ภายหลัง แต่แหล่ง Asura เดิมยังปิดอยู่ รายละเอียดและวิธีย้อนกลับอยู่ใน [docs/MANGA_NOTIFIER_IMPORT.md](docs/MANGA_NOTIFIER_IMPORT.md)

หน้า **เว็บไซต์ต้นทาง** แยกทะเบียนเว็บไซต์ออกจากแหล่งรายเรื่องแล้ว เพิ่ม/แก้ไข/ลบเว็บไซต์ได้โดยไม่ต้องสร้างเรื่องจำลอง ทะเบียนนี้เป็น metadata เท่านั้น; การเพิ่มเว็บไซต์ไม่เริ่มตรวจอัตโนมัติ Asura Scans และ O Translations (OTL) ถูกลงทะเบียนใน private JSON เป็นสถานะรอ Adapter และตรวจสิทธิ์ Asura ได้ HTTP 403 challenge; OTL ยังไม่มีช่องทาง RSS/API ที่ยืนยันให้ใช้กับโครงการนี้

แหล่ง metadata ที่ตรวจสอบช่องทางทางการแล้วและข้อจำกัด ดู [docs/ALLOWED_METADATA_SOURCES.md](docs/ALLOWED_METADATA_SOURCES.md) ปัจจุบัน private data เปิด MangaDex ENG 2 แหล่ง, Thunder ENG 12 แหล่ง และ QiManga ENG 1 แหล่ง ตรวจทุก 60 นาทีผ่าน GitHub Actions โดยใช้ API/RSS สาธารณะ รอบแรก MangaDex เก็บตอนล่าสุดเป็นจุดเริ่มต้นโดยไม่แจ้งย้อนหลัง ตอนเดิมของ Thunder/QiManga ยังอยู่และไม่เพิ่มเลขตอนเก่าซ้ำ แหล่ง Asura ยังคงปิดการตรวจ

## เริ่มใช้งานบน Windows

1. ติดตั้ง Python 3.10+ และ Node.js รุ่นที่รองรับ Vite (Node 20.19+ หรือ 22.12+)
2. เปิด Terminal ใน `frontend/` แล้วรัน `npm ci` และ `npm run build`
3. กลับโฟลเดอร์หลัก รัน `python server.py` หรือดับเบิลคลิก `START_WINDOWS.bat`
4. เปิด `http://127.0.0.1:8765` หากเบราว์เซอร์ไม่เปิดเอง

หากยังไม่ได้ build frontend โปรแกรมยังเปิด UI เดิมใน `web/` ได้ ข้อมูล SQLite ชุดเดียวกันถูกใช้ทั้งสอง UI สำหรับแก้หน้า React ระหว่างพัฒนา ให้เปิด Python server ก่อน แล้วรัน `npm run dev` ใน `frontend/` และเข้า URL ของ Vite ที่แสดง (proxy `/api` ไป local server)

## ใช้งานหลัก

- ไปที่ **มังงะทั้งหมด → เพิ่มเรื่อง** ใส่ชื่อและ alias คั่นด้วย `|` กำหนดว่าติดตามหรือไม่
- ไปที่ **เว็บไซต์ต้นทาง → เพิ่มเว็บไซต์** เพื่อลงทะเบียนเว็บโดยไม่เริ่มตรวจอัตโนมัติ หรือเลือก **เพิ่มแหล่งรายเรื่อง** เพื่อผูก MangaDex, RSS/Atom, Thunder/QiManga RSS หรือการเพิ่มตอนเองกับเรื่องที่มีอยู่ ใส่ URL ที่ใช้ได้และได้รับอนุญาต พร้อมภาษาและรอบตรวจ 30–1440 นาที
- ไปที่ **ตั้งค่าระบบ** เลือกตรวจทุกเรื่องที่ผูกแหล่งข้อมูล หรือเฉพาะเรื่องที่ติดตาม ปุ่มตรวจรายแหล่งยังใช้ได้เสมอ “ทุกเรื่อง” ไม่ได้หมายถึงค้นหาทั้งเว็บไซต์
- หน้า **อัปเดตล่าสุด** แสดง release แยกตามแหล่งและภาษา หน้า **คิวงานแปล** บันทึก RAW, OCR, แปล, ตรวจคำ, ลงคำ, Publisher, เผยแพร่ แยกตาม release ID ตอน RAW ใหม่ของเรื่องที่ติดตามจะเข้าคิวอัตโนมัติ; ตอนเก่าหรือ ENG เพิ่มเข้าคิวได้จากหน้าอัปเดต ไม่มีการรวมตอนกำกวมข้ามเว็บอัตโนมัติ
- ตารางมีค้นหาทันที จัดเรียง แบ่งหน้า เลือก/ปรับความกว้างคอลัมน์ และเก็บค่าหน้าจอใน localStorage หน้า **มังงะทั้งหมด/รายการติดตาม** เลือกหลายเรื่องเพื่อเปลี่ยนสถานะติดตามแบบธุรกรรมเดียว
- หน้า **ปฏิทินอัปเดต** แสดงตารางรายเดือนภาษาไทย เลื่อนเดือน กรอง RAW/ENG/TH และเฉพาะเรื่องที่ติดตามได้ กดวันที่เพื่อดูรายการเต็ม วันที่อ้างอิงเวลาที่ตรวจพบในเขตเวลาไทย ไม่ใช่วันปล่อยตอนที่คาดการณ์ บนมือถือเลื่อนตารางแนวนอนเพื่อดูครบสัปดาห์
- หน้า **ฐานข้อมูล** ส่งออก JSON ครบทุกตาราง, ส่งออกตอน CSV และนำเข้า JSON schema 2; ก่อนนำเข้าโปรแกรมสำรอง SQLite เดิมเป็น `*.pre-import-*.bak` และใช้ transaction หากไฟล์ผิดรูปแบบข้อมูลเดิมจะไม่ถูกแทนที่

## แหล่งข้อมูลและข้อจำกัด

- MangaDex: ใช้ URL `https://mangadex.org/title/<UUID>` ตัว adapter เรียก feed API สูงสุด 100 รายการล่าสุดต่อครั้ง ไม่มีการดาวน์โหลดภาพ
- RSS/Atom: ใช้ feed ที่เผยแพร่และอนุญาต รายการต้องมีชื่อเรื่องหรือ alias กับเลขตอนหลัง `Chapter`, `Ch`, `ตอน` หรือ `第` รูปแบบอื่นต้องมี adapter เฉพาะ
- Thunder/QiManga RSS: ใช้ URL หน้าเรื่อง `https://en-thunderscans.com/comics/<slug>` หรือ `https://qimanga.com/series/<slug>` พร้อมภาษา ENG ตัว `site_feed` เรียกฟีดสาธารณะของเว็บและรับเฉพาะชื่อเรื่อง/ลิงก์ตอนที่ตรงกัน Thunder อ่านสูงสุด 6 หน้าฟีดต่อรอบ; ถ้าเรื่องยังไม่อยู่ในช่วงฟีด จะแสดง “รอตอนใหม่ใน RSS” ไม่ได้ยืนยันเลขตอนล่าสุด ณ เวลานั้น
- Manual: เพิ่ม URL ตอนเอง ไม่มีการดึงเว็บไซต์อัตโนมัติ
- Suwayomi (ทดลอง): ใช้ workflow **Inspect Suwayomi extension metadata** เพื่ออ่านสถานะ Extension และรายการแหล่งผ่าน GraphQL API ของ Suwayomi หากระบุ Manga ID จะอ่านจำนวนตอนที่ Suwayomi บันทึกไว้แล้ว การตรวจนี้ใช้คำสั่งอ่านข้อมูลเท่านั้นและแยกจากรอบแจ้งเตือน ดูการตั้งค่า Secrets และข้อจำกัดใน [docs/SUWAYOMI_PROBE.md](docs/SUWAYOMI_PROBE.md)
- scheduler local ทำงานขณะเปิดโปรแกรม ตรวจแหล่งทีละรายการ หากผิดพลาดจะหน่วงรอบอัตโนมัติแบบ exponential backoff สูงสุด 1,440 นาที; ไม่รับประกันเวลาตรวจแน่นอน
- Asura ไม่มี RSS ที่ยืนยันได้ และข้อกำหนดห้าม scrape โดยไม่ได้รับอนุญาต เจ้าของเลือกให้อ่านหน้ารายการ `/comics` หนึ่งคำขอต่อรอบ ใช้กับหน้าอัปเดตวันนี้ เรื่องใหม่ และเรื่องที่ติดตาม ไม่รวมในสรุปรายวัน ไม่หลบ paywall, CAPTCHA หรือ access control
- หน้า “การแจ้งเตือน” และสถานะ Actions แสดงข้อจำกัดตามจริง Discord มีคิวแจ้งเตือนใน Worker สำหรับตอนใหม่ของเรื่องที่ติดตามหลังบันทึก private JSON สำเร็จ ใช้ `MW_DISCORD_WEBHOOK_URL` ใน GitHub Actions Secret และทดสอบส่งข้อความจริงสำเร็จแล้ว; ยังไม่พบตอนใหม่จริงหลังเปิดระบบ Telegram, Push, IndexedDB sync และ offline data cache ยังไม่มี
- Python local server ผูก `127.0.0.1` เท่านั้นและ **ไม่มี auth** ห้ามเปิดสู่ LAN/Internet ตรง ๆ; รายละเอียดเป้าหมาย cloud และข้อจำกัด GitHub Pages อยู่ใน [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) Supabase ไม่ใช่ข้อกำหนดหลัก
- หน้า **อัปเดตวันนี้** (เฉพาะเว็บออนไลน์) แสดงทุกเรื่องที่ Thunder/QiManga/Mgeko/Asura/MangaDex (ภาษาอังกฤษ) ลงวันนี้หรือเมื่อวานตามเวลาไทย เรื่องที่ติดตามอยู่บนสุด กรองเว็บ ค้นหา และซ่อนนิยายได้ ใช้ข้อมูลที่ Worker เก็บไว้ชุดเดียวกับสรุปรายวัน จึงมีข้อมูลเมื่อเปิดสรุปรายวันแล้วเท่านั้น
- หน้า **เรื่องใหม่** (เฉพาะเว็บออนไลน์) แสดงเรื่องที่ Thunder/QiManga/Asura/MangaDex ลงตอน 0 หรือ 1 และเรื่องที่ Mgeko เพิ่งเพิ่ม ช่วง 7 หรือ 30 วัน Worker จำไว้ 120 วัน (MangaDex 31 วัน) ใน `daily-digest.json` เริ่มเก็บปลายเดือนธันวาคม 2026 จึงไม่มีเรื่องที่เปิดก่อนหน้านั้นครบ
- ปุ่ม **ติดตาม** ในสองหน้านี้ใช้ได้ทั้ง 5 เว็บ กดแล้ว Worker จะตรวจเรื่องนั้นจากเว็บนั้นและแจ้งตอนใหม่ใน Discord ช่องแจ้งเตือนเดิม (`MW_DISCORD_WEBHOOK_URL`) รอบตรวจแรกเก็บตอนล่าสุดเป็นจุดเริ่มต้นโดยไม่แจ้ง กดซ้ำเพื่อเลิกติดตามเฉพาะเว็บนั้น เรื่องเดียวกันจากคนละเว็บเก็บแยกกันและไม่รวมให้อัตโนมัติ
- Mgeko ไม่มี RSS จึงอ่าน HTML หน้ารายการสาธารณะตามที่เจ้าของเลือก แม้ข้อกำหนดของเว็บห้ามใช้บอต ไม่เกิน 6 หน้าต่อรอบ เก็บเฉพาะชื่อ เลขตอน ลิงก์ และเวลาโดยประมาณ ไม่รวมในสรุปรายวัน ส่ง Discord เฉพาะเรื่องที่ติดตาม และอาจใช้ไม่ได้หากเว็บบล็อกหรือเปลี่ยนหน้า
- สรุปรายวัน: Worker ส่งรายการทุกเรื่องที่ Thunder/QiManga ลงในฟีด RSS ไป Discord ช่องแยกวันละครั้งหลัง 21:00 น. เวลาไทย พร้อม ⭐ เรื่องที่ติดตาม เมื่อตั้ง Secret `MW_DISCORD_DAILY_WEBHOOK_URL` ดู [DEPLOYMENT.md](DEPLOYMENT.md)
- วิธีเปิดเว็บแบบ private ตั้งแต่ต้นจนจบอยู่ใน [DEPLOYMENT.md](DEPLOYMENT.md) Pages แสดง UI, Netlify ให้ API, private repo เก็บ JSON, Worker ตรวจ MangaDex และฟีด Thunder/QiManga ทุกชั่วโมงโดยประมาณ ปุ่มตรวจทันทีใน UI cloud ยังปิดอยู่
- `npm audit` ยังรายงาน advisory ระดับ high ใน Vite/picomatch toolchain ที่ใช้ build/dev (ยังไม่มี picomatch รุ่นแก้ใน registry ณ วันที่ตรวจ) เปิด Vite dev server เฉพาะ loopback และตรวจอัปเดต dependency ก่อนเปิด cloud

## ทดลองอ่าน Extension จากคลาวด์

ตั้งค่า Actions Secrets ชื่อ `MW_SUWAYOMI_ORIGIN`, `MW_SUWAYOMI_USERNAME` และ `MW_SUWAYOMI_PASSWORD` โดยใช้ Suwayomi ที่ GitHub Actions เข้าถึงได้ผ่าน HTTPS พอร์ต 443 และเปิด Basic Auth จากนั้นกด Run workflow และระบุ package ของ Extension ที่ต้องการตรวจ ผลใน Actions แสดงสถานะติดตั้ง จำนวนแหล่ง และจำนวนตอนที่บันทึกไว้เมื่อส่ง Manga ID

เรียกจากเครื่องพัฒนาด้วย `python suwayomi_probe.py --package <package>` หรือเพิ่ม `--manga-id <id>` ได้เมื่อกำหนด `MW_SUWAYOMI_ORIGIN`, `MW_SUWAYOMI_USERNAME`, `MW_SUWAYOMI_PASSWORD` ใน environment ของเครื่องโดยไม่บันทึกลงไฟล์หรือ shell history รายการว่างอาจหมายถึง Suwayomi ยังไม่มี metadata ตอนที่เก็บไว้

## ข้อมูลเดิมและการย้อนกลับ

โปรแกรมใช้ `data/mangawatcher.sqlite3` หรือ `data/mangapulse.sqlite3` เดิมหากยังไม่มีชื่อใหม่ ก่อน migration ตาราง `settings` หรือ `translation_tasks` จะสร้างไฟล์ `*.pre-settings-*.bak` หรือ `*.pre-tasks-*.bak` ใน `data/` หากต้องย้อนกลับ ให้ปิดโปรแกรม คัดลอกไฟล์สำรองที่ต้องการทับฐานข้อมูลที่ใช้งาน แล้วเปิดใหม่ เก็บ SQLite, JSON export และ `.bak` เป็นส่วนตัว อย่านำเข้าคอมมิตหรืออัปโหลดสาธารณะ

## ทดสอบ

```text
python -m unittest discover -s tests -v
node --check web/app.js
node --test cloud/cloud.test.mjs
cd frontend
npm ci
npm test
npm run build
npm run lint
```

ตรวจ HTTP แบบ local ได้ด้วย `python server.py --no-browser --no-scheduler` แล้วเปิด `/api/state` หรือ `/api/export` เทสต์อัตโนมัติ mock เครือข่าย; รอบ GitHub Actions วันที่ 20 พฤศจิกายน 2026 ยืนยันการอ่าน RSS Thunder/QiManga จริงแต่ยังไม่พบรายการของเรื่องส่วนตัวในช่วงฟีดล่าสุด อุปกรณ์ Android/iPhone จริงและการติดตั้ง PWA/offline ยังไม่ได้ยืนยัน PWA เก็บเฉพาะไฟล์หน้าเว็บ ไม่เก็บข้อมูลมังงะ/API ส่วนตัว

## MW-RESUME-01 — Notifier Bridge (staging)

เพิ่มการซิงก์ metadata แบบอ่านอย่างเดียวจาก Manga Notifier และเพิ่มมังงะจาก URL ผ่านหน้า Cloud โดยไม่เปลี่ยนระบบเดิมหรือเปิดตรวจเว็บเพิ่มโดยอัตโนมัติ ดูขั้นตอนและข้อจำกัดที่ [docs/MW-RESUME-01.md](docs/MW-RESUME-01.md) ต้องตั้ง Secret และอนุมัติ deploy แยกก่อนใช้งานจริง.
