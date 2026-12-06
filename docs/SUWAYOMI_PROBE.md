# ตรวจอ่าน Extension ผ่าน Suwayomi (ขั้นทดลอง)

MangaWatcher มี workflow แบบ **กดรันเองเท่านั้น** ชื่อ **Inspect Suwayomi extension metadata** ใช้ GraphQL ของ Suwayomi อ่าน Extension ที่ระบุด้วย package name, เวอร์ชัน, สถานะติดตั้ง และแหล่งที่ Extension ให้บริการ หากใส่ Manga ID ของ Suwayomi จะอ่านจำนวนตอนที่ **Suwayomi เก็บไว้แล้ว** และตัวอย่าง metadata ตอนหนึ่งรายการ เพื่อตรวจว่า Manga ID นั้นผูกกับแหล่งใน Extension ที่เลือก คำขอเป็น GraphQL `query` เท่านั้น ไม่เรียก mutation สำหรับค้นหา/refresh/ดาวน์โหลด และไม่แก้ private JSON หรือส่ง Discord

อ้างอิง [Suwayomi GraphQL API](https://github.com/Suwayomi/Suwayomi-Server/blob/master/CONTRIBUTING.md) และ [schema ของ Suwayomi-VUI](https://github.com/Suwayomi/Suwayomi-VUI/blob/main/schema.graphql) รุ่นของ Suwayomi อาจเปลี่ยน schema ได้ ผลทดสอบใน repo เป็น mock; **ยังไม่ได้เชื่อม Suwayomi จริง**

## เตรียม Suwayomi และ Secrets

1. รัน Suwayomi บนเครื่องหรือโฮสต์ที่ GitHub Actions เข้าถึงได้ตลอดเวลาที่ต้องตรวจ ตั้งค่าการยืนยันตัวตน `server.authMode = "basic_auth"` และ HTTPS ที่มี certificate ใช้งานได้จริง ตาม[คู่มือตั้งค่า Suwayomi](https://github.com/Suwayomi/Suwayomi-Server/blob/master/docs/Configuring-Suwayomi%E2%80%90Server.md) ไม่เปิดเซิร์ฟเวอร์แบบไม่มี auth สู่ Internet โปรเจกต์นี้ยังไม่รองรับ `simple_login` หรือ `ui_login` สำหรับ probe
2. ใน repo `Sillvy3635/MangaWatcher` ไป **Settings → Secrets and variables → Actions → New repository secret** แล้วตั้ง `MW_SUWAYOMI_ORIGIN` เป็น origin HTTPS ของเซิร์ฟเวอร์ เช่น `https://your-suwayomi.example` โดยไม่มี path, query, fragment หรือข้อมูลบัญชี ตั้ง `MW_SUWAYOMI_USERNAME` และ `MW_SUWAYOMI_PASSWORD` เป็น Basic Auth ของ Suwayomi ห้ามใส่ค่าเหล่านี้ใน public repo, `.env`, workflow input หรือแชต
3. เปิด [Actions → Inspect Suwayomi extension metadata](https://github.com/Sillvy3635/MangaWatcher/actions/workflows/suwayomi-probe.yml) → **Run workflow** ใส่ `extension_package` ตาม package name ที่ Suwayomi แสดงจริง เช่นรูปแบบ `eu.kanade.tachiyomi.extension.en.<ชื่อ>` จะเว้น `manga_id` ไว้ก่อนได้ หากใส่ ID ต้องเป็น **Manga ID ของ Suwayomi** ไม่ใช่ MangaWatcher ID
4. อ่านผลใน log: `installed`, `obsolete`, `source_count` และ `stored_chapter_count` (เมื่อใส่ Manga ID) เป็นเพียงสถานะ/จำนวน ไม่แสดงชื่อเรื่อง ลิงก์ตอน หรือรหัสผ่าน ถ้า `stored_chapter_count` เป็นศูนย์ แปลว่า Suwayomi ยังไม่มีรายการตอนที่บันทึกไว้ **ไม่ได้แปลว่าเว็บต้นทางไม่มีตอน**

Probe รับเฉพาะ HTTPS พอร์ต 443 ที่ DNS ชี้ IP สาธารณะ ตรึง IP หลังตรวจ TLS, ไม่ตาม redirect และ retry แบบหน่วงเมื่อ 429/5xx ดังนั้น URL `localhost`, LAN หรือเซิร์ฟเวอร์ที่เปิดเฉพาะในเครื่องจะใช้กับ GitHub Actions ไม่ได้ การเปิด Suwayomi บนคลาวด์อาจมีค่าใช้จ่ายหรือข้อจำกัดของผู้ให้บริการ ต้องตรวจโควตาเองก่อนใช้ต่อเนื่อง

## ขอบเขตสำคัญ

- การอ่าน Extension **ไม่ใช่** การอนุญาตให้ดึงข้อมูลจากทุกเว็บที่ Extension รองรับ ยังไม่ติดตั้ง Extension ไม่ทำ source refresh และไม่ข้าม CAPTCHA, paywall หรือ access control
- [ข้อกำหนด Asura Scans](https://asurascans.com/terms-of-service) ยังต้องตรวจและขอสิทธิ์สำหรับการเข้าถึงอัตโนมัติที่เกี่ยวข้อง แม้ Suwayomi จะมี Extension นั้นอยู่
- ขั้นถัดไปคือทดสอบการอ่าน Extension จริงกับ Suwayomi ที่เจ้าของตั้งค่าไว้ ตรวจความตรงของ source/Manga ID และสิทธิ์แหล่งข้อมูล ก่อนพิจารณาเชื่อมกับ Worker และ Discord ไม่มีการเพิ่มข้อมูลจำลองใน private database
