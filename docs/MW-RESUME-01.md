# MW-RESUME-01 — Tracking Engine Integration (staging)

## สถานะ
- โค้ดที่ส่งมอบเป็นสำเนาสำหรับทดสอบ ไม่ได้ deploy, commit หรือ push ไปยัง repository จริง ไม่เปลี่ยน `MangaWatcher-Data` / `manga-notifier` เดิม
- ใช้ Notifier Bridge แบบ read-only เพื่อรับ metadata ที่ Manga Notifier บันทึกไว้ ไม่เริ่มตรวจเว็บเพิ่ม ไม่เรียก AI และไม่เก็บ Token ใน frontend
- รองรับ Thunder, QiManga, Vortex, Kakao ที่อยู่ใน **รายการติดตามปัจจุบันของ Notifier เท่านั้น**; ไม่เปิด Asura หรือ OTL, ไม่เพิ่ม HTML scraping และไม่อ้างสิทธิ์เข้าถึงต้นทางใหม่
- Cloud Worker อ่าน `manga_list.json` และ `manga_tracker.json` จาก commit เดียวกันผ่าน GitHub API และ token แยกแบบ Contents: Read-only; cache หนึ่งชุดต่อรอบ
- ผูกข้อมูลตาม URL/provider, ภาษา, ชื่อหรือ alias ที่ตรงกัน และตรวจลิงก์ตอน; เก็บ source ID, release ID และงานแปลเดิม เพิ่มเพียงตอนเลขใหม่กว่าเดิม ไม่ส่ง Discord จาก Bridge (Notifier เดิมเป็นผู้ส่ง)
- ข้อมูล Notifier มีเฉพาะตอนล่าสุด ไม่สามารถยืนยันตอนกลางทุกตอน, วันที่เผยแพร่หรือความสดของต้นทางได้ หากข้อผิดพลาดหรือไม่มีข้อมูล ให้รักษาประวัติเดิม; ไม่ใช้ประวัติเก่าแทนแหล่งที่ปิดอยู่
- ถ้า URL หายจากรายการเดิมและมีหนึ่ง URL ที่ชื่อ/alias ตรงกันใน Notifier ปัจจุบัน จะเสนอ URL ในประวัติระบบให้เจ้าของตรวจสอบ ไม่เปลี่ยน URL เอง (กรณีชื่อซ้ำหรือไม่พบจะหยุด) HTTP 403 ไม่ถือเป็น URL เปลี่ยน
- Native source และ Worker เดิมยังใช้ได้; หากเปิดตรวจเรื่องเดียวกันคู่กับ Notifier ทั้งสองระบบเดิมอาจส่งซ้ำได้ Bridge ไม่สร้างการแจ้งเตือนใหม่ ส่วน outbox เดิมยังคงทำงาน

## เปิดใช้งานภายหลังอนุมัติ deploy
1. สำรอง private JSON ปัจจุบันผ่านหน้า **ฐานข้อมูล → ส่งออก** และเก็บโค้ดเดิมก่อนนำไฟล์จาก staging ไปแทนใน code repository เท่านั้น ห้ามนำไฟล์ส่วนตัวลง public repo
2. นำโค้ดไปทดสอบบน branch แยกก่อน; deploy backend Netlify และ GitHub Pages ให้ตรงรุ่น (API มี route `quick-add` ใหม่) โดยไม่เปลี่ยน secret เดิม
3. สร้าง fine-grained GitHub token ที่จำกัด repo `manga-notifier` และสิทธิ์ Contents: Read-only เท่านั้น ใส่ GitHub Actions Secret ของ **MangaWatcher** ชื่อ `MW_NOTIFIER_TOKEN` ห้ามส่งค่า token มาในแชต และไม่จำเป็นต้องตั้งใน Netlify
4. เข้า **เว็บไซต์ต้นทาง → แหล่งรายเรื่องที่เพิ่มไว้ → แก้ไข** เลือกเรื่องเดียวที่มีใน Notifier เดิม (แนะนำ Kakao หรือ Vortex ที่เดิมเป็น manual), เลือก Adapter **Notifier Bridge (ซิงก์รายการเดิม)**, ภาษา RAW สำหรับ Kakao หรือ ENG สำหรับแหล่งอื่น, เปิดใช้งานและบันทึก ตรวจว่ามังงะมีสถานะติดตาม
5. รัน `Update manga metadata` ใน GitHub Actions กด `test_discord: false` หรือรอรอบตามปกติ ตรวจ source ID และประวัติเดิม; สถานะ "ซิงก์จาก Notifier (ไม่ใช่การตรวจเว็บสด)" ยืนยันการอ่าน snapshot เท่านั้น ไม่ใช่การเพิ่งตรวจเว็บไซต์
6. สังเกตรอบที่ Notifier เดิมตรวจพบตอนใหม่จริง: หน้า MangaWatcher ต้องแสดงตอนใหม่หนึ่งรายการ, Discord เดิมแจ้งตามปกติ และ Bridge ไม่สร้างข้อความซ้ำ. ขยายเฉพาะแหล่งที่ต้องการหลังทดสอบผ่าน
7. หากต้องย้อนกลับ ให้แก้ Adapter/เปิดปิด source คืนตามที่สำรองไว้ ไม่ต้องลบเรื่องหรือตอนเก่า; กรณี rollback code รุ่นก่อน อาจต้องเปลี่ยน kind `notifier` กลับก่อน เนื่องจากรุ่นเก่าไม่รู้จัก kind ใหม่. ไม่ restore snapshot เก่าทับข้อมูลใหม่โดยอัตโนมัติ

## เพิ่มเรื่องจาก URL
ปุ่ม **เพิ่มจากลิงก์** บนหน้า Cloud ภาพรวม/คลัง/รายการติดตาม:
- วาง URL หน้าเรื่อง (HTTPS ไม่มี query/fragment), ตรวจชื่อที่แนะนำจาก slug (ยังไม่ใช่ metadata จากเว็บไซต์) หรือกรอกชื่อให้ตรงจริง แล้วบันทึก
- ระบบสร้าง manga + source ใน mutation เดียว ตรวจอัตโนมัติ ENG สำหรับ URL MangaDex, Thunder, QiManga ที่รองรับ
- หากมี URL เดิมจะเปิดสถานะติดตามของเรื่องเดิมโดยไม่สร้างหรือเปิด source ซ้ำ; source ที่ปิดอยู่ยังคงปิดอยู่
- เว็บอื่นเก็บแบบ manual/disabled และแสดงว่าไม่รองรับตรวจอัตโนมัติ ไม่ส่งคำขอออกไป ไม่แก้ไข watchlist ของ Manga Notifier
- ถ้าจะใช้ Bridge กับเรื่องใหม่ใน Notifier ต้องเพิ่ม/อนุญาตข้อมูลฝั่ง Notifier ตามวิธีเดิมก่อน แล้วผูก source ใน MangaWatcher ด้วย Adapter Bridge
- ป้ายมุมบนแสดงเวลาที่บันทึกการตรวจล่าสุดในข้อมูล ไม่ใช่สถานะ Actions แบบสด; Local SQLite เดิมยังรองรับการเปิด backup แต่ Bridge ทำงานเฉพาะ Cloud Worker

## การทดสอบ
ทดสอบด้วย mock network และสำเนาข้อมูลแบบอ่านเข้าหน่วยความจำเท่านั้น ไม่ทำ live check: Python unittest, cloud API model tests, frontend auth tests, build/lint และ browser staging smoke test ตามรายงานส่งมอบ. Snapshot ที่แนบมากับงานมี 17 active URL ตรงกันกับ Notifier; ทดสอบ sync จำลองทุกแหล่ง 17/17, รักษา release 25/25, ไม่เพิ่มข้อมูลเดิมซ้ำ. ประวัติ Asura 6 เรื่องยัง manual/disabled และไม่มีการแก้ไฟล์ private data.

## ยังไม่อยู่ในรุ่นนี้
การตั้ง token จริงและ deploy, ตรวจ live GitHub/Discord, การแทน Notifier ทั้งหมด, การเขียน Watchlist ของ Notifier จากเว็บ, การดึงชื่อและรูปปกจาก metadata อัตโนมัติทุกเว็บไซต์, การกู้ URL แบบอัตโนมัติเต็มรูปแบบ และคำสั่ง Run Actions จากหน้าเว็บ.

### คำสั่งตรวจซ้ำ
- จาก root: `python -m unittest discover -s tests -v`, `node --test cloud/cloud.test.mjs`, `node --check web/app.js`
- จาก frontend: `npm ci`, `npm test`, `npm run build`, `npm run lint`
- Smoke test (optional): ติดตั้ง Playwright แยกใน frontend ชั่วคราวและ Chromium ตามคู่มือ Playwright; build Pages แบบ fixture ด้วย `VITE_API_MODE=pages VITE_API_BASE_URL=https://mock-api.invalid VITE_BASE_PATH=/MangaWatcher/` แล้วใช้ `node frontend/scripts/smoke-resume.mjs` จาก root. อย่า deploy build ทดสอบที่ใช้ mock-api.invalid.
