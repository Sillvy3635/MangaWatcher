# เปิด MangaWatcher ออนไลน์

โครงสร้าง Production: [GitHub Pages](https://github.com/Sillvy3635/MangaWatcher) ให้บริการหน้าเว็บ, Netlify Functions ให้บริการ API/OAuth, และ `Sillvy3635/MangaWatcher-Data` แบบ private เก็บ JSON ส่วน GitHub Actions ตรวจตอนทุกชั่วโมง คอมพิวเตอร์ส่วนตัวไม่ต้องเปิดทิ้งไว้ ไม่มี Supabase ข้อมูลจริงไม่อยู่ใน public repository

> สถานะเอกสาร: ไฟล์ build/API/Worker ผ่านการทดสอบด้วย mock ในเครื่อง การ deploy และการทดสอบบัญชีจริงต้องทำตามขั้นตอนนี้หลังตั้งค่า Netlify และ GitHub ที่เจ้าของควบคุม ค่าใช้จ่าย 0 บาท/เดือนเป็นเป้าหมายภายในโควตาฟรีของบัญชีจริง ไม่ใช่คำรับประกัน

โค้ดถูก push ขึ้น public repository แล้ว และ private data repository มี commit เริ่มต้น `ba74ec7` Netlify Site จริงคือ `https://mangawatcher.netlify.app` โดยตั้งค่าตัวแปรครบทั้ง 12 ตัวและ deploy รอบ `6afda77b16a0a2d2a2ad2c1e` แล้ว ปัจจุบัน `/api/session` ตอบ HTTP 401 (`กรุณาเข้าสู่ระบบด้วย GitHub`), CORS อนุญาต `https://sillvy3635.github.io`, และ `/api/auth/start` ส่ง HTTP 302 ไป GitHub OAuth พร้อมใช้งานแล้ว ส่วน Workflow Pages [#44315180831](https://github.com/Sillvy3635/MangaWatcher/actions/runs/44315180831) เผยแพร่สำเร็จและ `https://sillvy3635.github.io/MangaWatcher/` (รวมถึง `?view=queue`, `manifest.webmanifest`, `sw.js`) ตอบ HTTP 200 แล้ว

## 1. เตรียมข้อมูลเดิม

1. เก็บ `data/mangawatcher.sqlite3` หรือ `data/mangapulse.sqlite3` และไฟล์ `.bak` เดิมไว้นอก public repo
2. เปิด local app ด้วย `python server.py` แล้วใช้หน้า **ฐานข้อมูล → สำรอง JSON ทั้งหมด** เพื่อได้ไฟล์ schema 2 ตรวจว่ามีเรื่อง/แหล่ง/ตอนตามจริง ไฟล์นี้เป็นข้อมูลส่วนตัว **ห้าม commit**
3. Repository `MangaWatcher-Data` เริ่มจาก commit `ba74ec7` และมีข้อมูลที่ย้ายจาก private `manga-notifier` ภายหลัง ก่อนนำเข้า JSON สำรองจาก local ต้องส่งออก JSON ที่อยู่บน cloud ปัจจุบันและตรวจการรวมข้อมูล อย่านำเข้าไฟล์ที่ทับข้อมูลเดิมโดยไม่ตรวจ

## 2. ตรวจ repository สาธารณะที่ส่งขึ้นแล้ว

Repository โค้ดคือ `https://github.com/Sillvy3635/MangaWatcher` และ branch `main` มี commit `57106da` แล้ว โค้ด public มีเฉพาะ source, workflow และตัวอย่างตัวแปรเปล่า ก่อน push ครั้งถัดไป ตรวจว่าไม่มี `data/`, `.env`, `*.sqlite3`, backup หรือ token ในรายการ `git status` และ `git ls-files`

```powershell
python scripts/check_public_repo.py
git status --short
git log -1 --oneline
git ls-remote origin main
```

ถ้าเครื่องใช้ GitHub บัญชีอื่น ให้เข้าสู่ระบบ Git Credential Manager ด้วยบัญชี `Sillvy3635` หรือให้สิทธิ์เขียน repository แก่บัญชีที่ใช้ ห้ามส่ง token ผ่านแชตหรือใส่ token ใน remote URL

## 3. สร้าง Netlify API Site

Netlify Site `mangawatcher` สร้างแล้วจาก **Sillvy3635/MangaWatcher** branch `main` โดยใช้ `netlify.toml` ที่ root (`publish = netlify/public`, `functions = netlify/functions`) และเผยแพร่ที่ `https://mangawatcher.netlify.app/` Site นี้ให้บริการ API เท่านั้น หน้าเว็บหลักอยู่บน Pages

เปิด [Environment variables](https://app.netlify.com/projects/mangawatcher/configuration/env) ของ Netlify Site จริง แล้วตั้งค่า:

| ตัวแปร | ค่า / ตำแหน่งที่ได้ |
| --- | --- |
| `MW_SITE_ORIGIN` | `https://mangawatcher.netlify.app` ไม่มี `/` ท้าย |
| `MW_FRONTEND_ORIGIN` | `https://sillvy3635.github.io` |
| `MW_FRONTEND_BASE_PATH` | `/MangaWatcher/` |
| `MW_GITHUB_CLIENT_ID` | Client ID จาก OAuth App ในขั้น 4 |
| `MW_GITHUB_CLIENT_SECRET` | Client secret จาก OAuth App; ใส่เฉพาะ Netlify |
| `MW_ALLOWED_GITHUB_ID` | `261384208` ซึ่งเป็น numeric ID ของ `Sillvy3635`; ตรวจซ้ำใน GitHub profile ก่อนเปิดใช้ |
| `MW_SESSION_SECRET` | สุ่มใหม่อย่างน้อย 32 ตัวอักษร; ใส่เฉพาะ Netlify |
| `MW_DATA_OWNER` | `Sillvy3635` |
| `MW_DATA_REPO` | `MangaWatcher-Data` |
| `MW_DATA_PATH` | `mangawatcher.json` |
| `MW_DATA_BRANCH` | `main` |
| `MW_DATA_TOKEN` | Fine-grained token สำหรับ private data repo ในขั้น 5; ใส่เฉพาะ Netlify |

สร้าง session secret บนเครื่องของเจ้าของด้วย PowerShell: `$b = New-Object byte[] 48; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); [Convert]::ToBase64String($b)` (หรือ `python -c "import secrets; print(secrets.token_urlsafe(48))"`) เก็บผลใน Netlify UI เท่านั้น ห้ามบันทึกลง repository การเปลี่ยนค่านี้จะทำให้ session เดิมหมดสิทธิ์ทันที

## 4. ตั้ง GitHub OAuth

ที่ GitHub บัญชี `Sillvy3635` ไป **Settings → Developer settings → OAuth Apps → New OAuth App** ตั้งชื่อ MangaWatcher, Homepage URL เป็น `https://sillvy3635.github.io/MangaWatcher/`, Authorization callback URL เป็น `https://mangawatcher.netlify.app/api/auth/callback` คัดลอก Client ID/secret ไปตั้งใน Netlify ขั้น 3 OAuth ขอ `read:user` เพื่อยืนยัน numeric user ID เท่านั้น GitHub access token ไม่ถูกส่งไป browser

## 5. ให้สิทธิ์ private data repository

ที่ **GitHub Settings → Developer settings → Personal access tokens → Fine-grained tokens** สร้าง token ที่จำกัด **Only select repositories → MangaWatcher-Data**, สิทธิ์ **Contents: Read and write**, กำหนดวันหมดอายุและแผนหมุนเวียน token ใส่ค่าเดียวกันใน Netlify `MW_DATA_TOKEN` และใน repository โค้ด **Settings → Secrets and variables → Actions → Secrets → New repository secret** ชื่อ `MW_DATA_TOKEN` อย่าใส่ token ใน Actions variable หรือ `VITE_*`

## 6. เปิด GitHub Pages

ที่ public repository ไป **Settings → Pages → Build and deployment → Source: GitHub Actions** จากนั้นไป **Settings → Secrets and variables → Actions → Variables** เพิ่ม `MW_API_ORIGIN` เป็น `https://mangawatcher.netlify.app` ค่า URL นี้เปิดเผยใน frontend ได้เพราะเป็นเพียง API address แล้วเปิด **Actions → Deploy MangaWatcher Pages → Run workflow** หรือ push commit ใหม่ Workflow `deploy.yml` ติดตั้ง dependencies, lint, build ด้วย `VITE_BASE_PATH=/MangaWatcher/`, สร้าง PWA/404 fallback และเผยแพร่ `frontend/dist` เมื่อผ่านแล้วเปิด `https://sillvy3635.github.io/MangaWatcher/`

Route ของหน้าเว็บใช้ `?view=queue` เป็นต้น จึง refresh แล้วไม่เจอ 404; `404.html` จะส่ง URL แบบ path กลับไป query route หากมี deep link เก่า ตัว service worker cache เฉพาะ static shell/assets ตาม build hash ไม่ cache API หรือ JSON ส่วนตัว

## 7. นำเข้าข้อมูลและเปิด Worker

1. เปิด Pages URL แล้วกด **เข้าสู่ระบบด้วย GitHub** ตรวจว่า callback กลับมาที่ Pages URL เดิมและ fragment `#mw_session=...` ถูกลบจาก address bar หลังโหลด บัญชีอื่นต้องถูกปฏิเสธ หลังอัปเดตรุ่นที่จำ login ให้เข้าสู่ระบบอีกครั้งหนึ่งเพื่อรับ signed app session อายุ 14 วัน จากนั้นปิดแท็บ/เปิดเว็บใหม่บนอุปกรณ์เดิมเพื่อตรวจว่ายังเข้าได้ กด **ออกจากระบบ** แล้วต้องกลับไปหน้า login; โหมดไม่ระบุตัวตนหรือการล้างข้อมูลเว็บไซต์จะต้อง login ใหม่ อย่าใช้โหมดจำ login บนเครื่องสาธารณะ
2. ไปหน้า **ฐานข้อมูล** และตรวจข้อมูล private ล่าสุด (20 พฤศจิกายน 2026: 22 เรื่อง/25 แหล่ง/25 ตอน) โดยเปิด MangaDex ENG 2, Thunder ENG 12 และ QiManga ENG 1 แหล่ง Asura และแหล่งอื่นยัง manual/disabled ก่อนนำเข้าข้อมูลชุดอื่น ให้ส่งออก JSON ปัจจุบันและตรวจการรวมข้อมูล เก็บ SQLite local เดิมไว้เป็น backup เพิ่มเติม
3. ที่ repository โค้ดไป **Actions → Update manga metadata → Run workflow** เพื่อทดสอบ Worker Workflow `manga-update.yml` รันตามเวลา `17 * * * *` (ทุกชั่วโมงโดยประมาณ) และ manual ได้ รอบ `#44664817174` ตรวจครบ 15 แหล่งโดยไม่มี error แต่ 13 แหล่ง Thunder/QiManga ยังไม่พบเรื่องในช่วง RSS ล่าสุด สถานะ `รอตอนใหม่ใน RSS` ไม่ใช่การยืนยันเลขตอนสด การเพิ่มแหล่งใหม่ต้องตรวจสิทธิ์และยืนยันการจับคู่เรื่องก่อน; ไม่มีรายการต้นทางจริงในโค้ดสาธารณะ
4. ตรวจ `MangaWatcher-Data/mangawatcher.json` และ commit history เฉพาะใน private repo ถ้าไม่มี source ที่ถึงรอบตรวจ Worker จะไม่เขียน commit ใหม่ หากตรวจแล้วมีการเปลี่ยนแปลงสถานะ/เวลา/ตอน จะเขียนเป็น batch commit พร้อม SHA conflict check

### ทดลองอ่าน Suwayomi Extension

การทดลองอ่าน Extension ผ่าน Suwayomi แยกจาก Worker และ Discord ใช้ workflow แบบกดรันพร้อม GitHub Actions Secrets ของ Suwayomi ตาม [docs/SUWAYOMI_PROBE.md](docs/SUWAYOMI_PROBE.md) ยังไม่ได้ยืนยันการเชื่อมต่อจริงหรือเปิดตรวจ Asura อัตโนมัติ

### ตั้งค่าการแจ้งเตือน Discord

1. ใน Discord Server ที่คุณดูแล ไป **Server Settings → Integrations → Webhooks → Create Webhook** เลือกช่องข้อความสำหรับ MangaWatcher แล้วคัดลอก Webhook URL เก็บไว้ส่วนตัว ([คู่มือ Discord](https://support.discord.com/hc/en-us/articles/228383668-Intro-to-Webhooks))
2. เปิด [Actions Secrets ของ MangaWatcher](https://github.com/Sillvy3635/MangaWatcher/settings/secrets/actions) → **New repository secret** ตั้งชื่อ `MW_DISCORD_WEBHOOK_URL` และวาง **URL อย่างเดียว** รูปแบบ `https://discord.com/api/webhooks/<ตัวเลข-ID>/<token>` เป็นค่า Secret ใน **public code repository** ที่รัน `manga-update.yml` อย่าใส่ `MW_DISCORD_WEBHOOK_URL=` นำหน้า, เครื่องหมายคำพูด, ลิงก์ช่อง/Invite, Actions Variables, Netlify, `.env`, private JSON หรือ frontend และไม่ต้องส่ง URL ในแชต ([คู่มือ GitHub](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets?tool=webui))
3. ไป [Actions → Update manga metadata](https://github.com/Sillvy3635/MangaWatcher/actions/workflows/manga-update.yml) → **Run workflow** เลือก `test_discord: true` แล้วรอผล `discord_test: sent` ใน log กับข้อความ “ทดสอบการเชื่อมต่อ” ในช่อง Discord ข้อความนี้ระบุว่าเป็นการทดสอบและไม่มีตอนจำลอง หากยังไม่ตั้ง Secret การรันแบบทดสอบจะล้มเหลวพร้อมข้อความแจ้งตรง ๆ
4. หลังทดสอบ ให้ใช้ค่า `test_discord: false` หรือปล่อยให้รันตามเวลา ระบบจะส่งเฉพาะ release ใหม่ของเรื่องที่ติดตามหลังการตรวจครั้งแรกของแหล่งนั้นและเมื่อ Worker บันทึก private JSON สำเร็จ รอบที่ไม่มีตอนใหม่จะไม่ส่งข้อความ คิว `settings.discord_outbox` เก็บเพียง release ID ของข้อความที่ยังไม่ยืนยันและลองใหม่ในรอบถัดไปเมื่อ Discord ตอบผิดพลาด `429` จะรอตาม `retry_after`; หากย้ายหรือยกเลิกช่อง ให้เปลี่ยน/ลบ Secret ที่ GitHub

ผลทดสอบจริงวันที่ 20 พฤศจิกายน 2026: [GitHub Actions run #44668209908](https://github.com/Sillvy3635/MangaWatcher/actions/runs/44668209908) สำเร็จ Worker รายงาน `discord_test: sent` และ Discord ตอบพร้อม message ID รอบนี้ `checked: 0`, `new: 0` จึงยังไม่ได้ยืนยันการแจ้งเตือนตอนใหม่จริง

การรันซ้ำหลังบันทึก receipt จะไม่ส่งตอนเดิมซ้ำ แต่หาก Worker หยุดระหว่างที่ Discord รับข้อความกับการบันทึก receipt อาจเห็นข้อความชุดนั้นซ้ำได้ ไม่ควรถือว่าเป็นการส่งแบบ exactly once ข้อความ Discord มีชื่อเรื่อง เลขตอน ภาษา แหล่ง และ URL ตอนเท่านั้น

หาก Secret มีค่าแต่รูปแบบ URL ผิด รอบตามเวลาจะยังตรวจมังงะและเก็บตอนที่ต้องแจ้งในคิวโดยไม่เผย Secret; ผลรันจะแสดง `invalid_webhook_secret` ให้แก้ค่า Secret แล้วรัน `test_discord: true` อีกครั้ง รอบทดสอบจะล้มเหลวพร้อมคำอธิบายจนกว่ารูปแบบ URL ถูกต้อง

### ตั้งค่าสรุปรายวันแยกช่อง Discord

สรุปวันละหนึ่งครั้งว่า Thunder และ QiManga ลงเรื่องอะไรบ้าง **ทุกเรื่องในฟีด RSS** ใส่ ⭐ หน้าเรื่องที่ติดตาม และ 🔒 หน้าตอนเสียเงิน ไม่รวม Asura แจ้งเตือนเดิมทำงานแยกตามปกติ

1. ใน Discord สร้าง Webhook ใหม่ของช่องที่ต้องการรับสรุป แล้วคัดลอก URL ห้ามส่งในแชต
2. ที่ [Actions Secrets](https://github.com/Sillvy3635/MangaWatcher/settings/secrets/actions) เพิ่ม Secret ชื่อ `MW_DISCORD_DAILY_WEBHOOK_URL` และวาง URL อย่างเดียว หากไม่ตั้ง ระบบสรุปจะไม่ทำงานและไม่อ่านฟีดเพิ่ม
3. ไป Actions → **Update manga metadata** → **Run workflow** เลือก `test_daily: true` แล้วดูข้อความทดสอบในช่องใหม่ รอบนี้ยังตรวจมังงะและส่งแจ้งเตือนที่ค้างในคิวเดิมตามปกติ

ทุกรอบ Worker เก็บตอนใหม่ไว้ใน `daily-digest.json` ของ private data repo รอบแรกหลัง 21:00 น. เวลาไทยจะส่งตอนที่ลงถึง 21:00 น. ตอนหลังจากนั้นไปอยู่ในสรุปวันถัดไป มีรอบเสริม 21:07, 21:27 และ 21:47 น. แต่ GitHub อาจเริ่มช้าหรือข้ามรอบได้ วันที่ไม่มีอัปเดตจะไม่ส่ง

หากอ่านฟีดไม่ครบ ข้อความจะแสดง ⚠️ และส่วนที่อ่านไม่ได้จะลองใหม่รอบถัดไป หากส่ง Discord ไม่สำเร็จ workflow จะล้มเหลวให้เห็นและส่งส่วนที่เหลือในรอบถัดไป หาก Worker หยุดระหว่างส่งกับบันทึก อาจเห็นข้อความซ้ำหนึ่งข้อความ ปิดสรุปได้โดยลบ Secret นี้

## 8. ตรวจ Production หลัง Deploy

| ตรวจ | ผลที่ต้องเห็น |
| --- | --- |
| Pages URL และ `?view=queue` หลัง refresh | โหลด UI ได้ ไม่ใช่ 404 |
| `/api/session` บน Netlify โดยไม่ login | HTTP 401, ไม่มีข้อมูลส่วนตัว |
| Login owner / บัญชีอื่น | owner เข้าได้, บัญชีอื่น 403 |
| Pages → Netlify API | CORS อนุญาตเฉพาะ `https://sillvy3635.github.io`; browser อื่นไม่ได้รับ `Access-Control-Allow-Origin` |
| นำเข้า/แก้ไข/ส่งออก | ข้อมูลอยู่ private repo, SHA เก่าตอบ 409, JSON backup ดาวน์โหลดได้ |
| Actions Worker | manual run สำเร็จ, source ที่ถึงรอบตรวจมี log และข้อมูลจริงเท่านั้น |
| Discord | `test_discord: true` ส่งข้อความทดสอบเข้าช่อง; หลังจากนั้นแจ้งเฉพาะตอนใหม่ของเรื่องที่ติดตาม |
| Android / iPhone / PC | เปิด layout ได้และเพิ่มไปหน้า Home/Install ได้; ตรวจเครื่องจริงก่อนถือว่าผ่าน |
| Public repo/Pages artifact | ไม่มี token, SQLite, JSON ข้อมูลจริง, `.env` หรือ backup |

Pages/API/Worker และการส่งข้อความทดสอบ Discord ผ่านการตรวจ live แล้ว การแจ้งเตือนตอนใหม่จริงยังไม่เกิดเหตุการณ์ให้สังเกต หากขั้นใดไม่ผ่าน ให้แก้และทดสอบใหม่ก่อนใช้ข้อมูลจริง PWA offline แสดงได้เฉพาะ shell; งานมังงะและ API ต้องมีอินเทอร์เน็ต Telegram/Push ยังไม่พร้อมใช้งาน

## ย้อนกลับและดูแลระบบ

- หน้าเว็บ: GitHub Actions/Pages เลือก deploy จาก commit ที่ผ่านก่อนหน้า หรือ revert commit แล้วรัน `deploy.yml` ใหม่
- API: ใช้ Netlify deploy history/rollback และตรวจ environment variables ไม่คัดลอก secret ลง log
- ข้อมูล: ส่งออก JSON backup ก่อน restore ใช้ GitHub commit history ของ private repo กู้รุ่นที่ต้องการ แล้วนำเข้า JSON ผ่านหน้าเว็บ; หากชน SHA ให้โหลดข้อมูลใหม่ก่อน ไม่ overwrite เงียบ ๆ
- หาก token รั่ว: revoke ที่ GitHub, สร้าง token ใหม่และอัปเดต Netlify/Actions secrets; หาก app session รั่ว ให้หมุน `MW_SESSION_SECRET`
- ตรวจโควตา [GitHub Actions/Pages](https://docs.github.com/en/billing/reference/actions-minute-multipliers) และ [Netlify Functions](https://docs.netlify.com/build/functions/usage-and-billing/) ในบัญชีจริงเป็นระยะ ตารางตรวจทุกชั่วโมงอาจล่าช้า ไม่รับประกันนาทีแน่นอน
