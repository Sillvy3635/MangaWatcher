"""Scheduled private JSON metadata checker. Never use local SQLite here."""

import base64
from datetime import datetime, timezone
import http.client
import ipaddress
import json
import os
import socket
import ssl
import time
from urllib.parse import quote, urlencode, urlsplit

from server import chapter_key, dex_id, dex_parse, rss_parse, select_feed_updates
from site_feeds import feed_urls, parse_site_feed
from discord_notify import deliver_pending, enqueue, post_message, webhook_endpoint
from notifier_bridge import read_notifier, candidate
import daily_digest

MAX_BYTES = 900_000
WAITING = {'site_feed': 'รอตอนใหม่ใน RSS', 'daily_list': 'รอตอนใหม่ในรายการเว็บ'}
# This one list page is about 1.1 MB; every other response keeps the normal limit.
LARGE_PAGES = {daily_digest.ASURA_LIST: 3_000_000}
USER_AGENT = 'MangaWatcher-cloud/0.1 (personal metadata tracker)'


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def public_endpoint(url):
    parts = urlsplit(url)
    if parts.scheme != 'https' or not parts.hostname or parts.username or parts.password or parts.port not in (None, 443):
        raise ValueError('worker รับเฉพาะ HTTPS พอร์ต 443')
    host = parts.hostname.encode('idna').decode('ascii')
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError('worker ไม่รับ URL ที่เป็น IP โดยตรง')
    addresses = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
        raise ValueError('ไม่อนุญาต URL เครือข่ายส่วนตัว')
    return parts, host, addresses[0][4][0]


class PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, address):
        super().__init__(host, timeout=15, context=ssl.create_default_context())
        self.address = address

    def connect(self):
        sock = socket.create_connection((self.address, 443), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def request_bytes(url, method='GET', body=None, token=None, tries=3):
    parts, host, address = public_endpoint(url)
    path = parts.path or '/'
    if parts.query:
        path += '?' + parts.query
    headers = {'Host': host, 'User-Agent': USER_AGENT, 'Accept': 'application/vnd.github+json' if token else 'application/json, application/rss+xml, application/atom+xml, application/xml, text/xml'}
    if token:
        if host != 'api.github.com':
            raise ValueError('token ใช้ได้กับ GitHub API เท่านั้น')
        headers['Authorization'] = 'Bearer ' + token
        headers['X-GitHub-Api-Version'] = '2026-03-10'
    if body is not None:
        headers['Content-Type'] = 'application/json'
    for attempt in range(tries):
        conn = PinnedHTTPS(host, address)
        try:
            conn.request(method, path, body=body, headers=headers)
            response = conn.getresponse()
            response_limit = 1_400_000 if token else LARGE_PAGES.get(url, MAX_BYTES)
            raw = response.read(response_limit + 1)
            if len(raw) > response_limit:
                raise ValueError('ข้อมูลที่รับเกินขนาดที่รองรับ')
            status = response.status
            if status in (301, 302, 303, 307, 308):
                raise ValueError('worker ไม่ตาม redirect')
            if status in (429, 500, 502, 503, 504) and method == 'GET' and attempt + 1 < tries:
                time.sleep(min(10, 2 ** attempt))
                continue
            return status, raw
        finally:
            conn.close()
    raise RuntimeError('คำขอไม่สำเร็จ')


def store_url(env):
    owner, repo = env['MW_DATA_OWNER'], env['MW_DATA_REPO']
    path = env.get('MW_DATA_PATH') or 'mangawatcher.json'
    branch = env.get('MW_DATA_BRANCH') or 'main'
    if not all(part and all(c.isalnum() or c in '-_.' for c in part) for part in (owner, repo)) or not path or '..' in path or path.startswith('/'):
        raise ValueError('ตั้งค่า private repository ไม่ถูกต้อง')
    base = 'https://api.github.com/repos/' + quote(owner) + '/' + quote(repo) + '/contents/' + '/'.join(quote(part) for part in path.split('/'))
    return base, branch


def read_store(env, requester=request_bytes):
    base, branch = store_url(env)
    status, raw = requester(base + '?ref=' + quote(branch), token=env['MW_DATA_TOKEN'])
    if status != 200:
        raise RuntimeError('อ่าน private JSON ไม่สำเร็จ (HTTP %s); นำเข้า backup ก่อนหากยังไม่มีไฟล์' % status)
    file = json.loads(raw)
    if file.get('encoding') != 'base64' or not file.get('sha') or file.get('size', MAX_BYTES + 1) > MAX_BYTES:
        raise ValueError('private JSON ไม่ถูกต้องหรือใหญ่เกินขนาด')
    snapshot = json.loads(base64.b64decode(file['content']))
    tables = snapshot.get('tables', {})
    if snapshot.get('schema_version') != 2 or any(not isinstance(tables.get(name), list) for name in ('manga', 'sources', 'releases', 'translation_tasks', 'logs', 'settings')):
        raise ValueError('private JSON schema ไม่ถูกต้อง')
    return snapshot, file['sha']


def write_store(env, snapshot, sha, requester=request_bytes):
    base, branch = store_url(env)
    content = json.dumps(snapshot, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    if len(content) > MAX_BYTES:
        raise ValueError('private JSON ใหญ่เกิน 900 KB; ต้องแบ่งไฟล์ก่อนบันทึก')
    body = json.dumps({'message': 'MangaWatcher: scheduled metadata check', 'content': base64.b64encode(content).decode('ascii'), 'sha': sha, 'branch': branch}).encode('utf-8')
    status, _ = requester(base, method='PUT', body=body, token=env['MW_DATA_TOKEN'], tries=1)
    if status in (409, 422):
        raise RuntimeError('ข้อมูลเปลี่ยนระหว่างตรวจ; ไม่เขียนทับ กรุณารันใหม่')
    if status not in (200, 201):
        raise RuntimeError('บันทึก private JSON ไม่สำเร็จ (HTTP %s)' % status)


def due(source, logs, current):
    if not source.get('checked'):
        return True
    errors = 0
    for log in sorted((row for row in logs if row['source_id'] == source['id']), key=lambda row: row['id'], reverse=True):
        if log['status'] != 'ผิดพลาด':
            break
        errors += 1
        if errors == 4:
            break
    minutes = min(1440, source['interval'] * (2 ** errors))
    try:
        checked = datetime.fromisoformat(source['checked'].replace('Z', '+00:00'))
        if checked.tzinfo is None:
            checked = checked.replace(tzinfo=timezone.utc)
        return (current - checked).total_seconds() >= minutes * 60
    except (ValueError, TypeError):
        return True


def check_source(source, manga, requester):
    if source['kind'] == 'mangadex':
        q = [('limit', '100'), ('order[publishAt]', 'desc'), ('contentRating[]', 'safe'), ('contentRating[]', 'suggestive'), ('contentRating[]', 'erotica')]
        for lang in {'ENG': ['en'], 'TH': ['th'], 'RAW': ['ja', 'ko', 'zh', 'zh-hk'], 'ALL': []}[source['lang']]:
            q.append(('translatedLanguage[]', lang))
        endpoint = 'https://api.mangadex.org/manga/' + dex_id(source['url']) + '/feed?' + urlencode(q)
        status, raw = requester(endpoint)
        if status != 200:
            raise RuntimeError('MangaDex HTTP %s' % status)
        return dex_parse(json.loads(raw), source['lang'])
    if source['kind'] == 'rss':
        status, raw = requester(source['url'])
        if status != 200:
            raise RuntimeError('RSS HTTP %s' % status)
        return rss_parse(raw, {**source, 'manga_title': manga['title'], 'aliases': manga['aliases']})
    if source['kind'] == 'site_feed':
        found = {}
        for endpoint in feed_urls(source):
            status, raw = requester(endpoint)
            if status != 200:
                raise RuntimeError('ฟีดเว็บไซต์ HTTP %s' % status)
            for item in parse_site_feed(raw, {**source, 'manga_title': manga['title'], 'aliases': manga['aliases']}, rss_parse):
                found[item['external_id']] = item
        return list(found.values())
    raise ValueError('ยังไม่มี adapter สำหรับแหล่งนี้')


def process_snapshot(snapshot, requester=request_bytes, current=None, notify_enabled=False, notifier_loader=None, feed_cache=None):
    current = current or datetime.now(timezone.utc)
    tables = snapshot['tables']
    manga_by_id = {row['id']: row for row in tables['manga']}
    mode = next((row['value'] for row in tables['settings'] if row['key'] == 'refresh_mode'), 'all')
    known = {(row['source_id'], row['external_id'], row['lang']) for row in tables['releases']}
    next_release = max((row['id'] for row in tables['releases']), default=0) + 1
    next_log = max((row['id'] for row in tables['logs']), default=0) + 1
    checked = added = 0
    notify_ids = []
    feed_cache = {} if feed_cache is None else feed_cache
    notifier_snapshot = None
    notifier_error = None
    lists = {}
    def followed_releases(source):
        # One read per site serves every followed series, also when that read fails.
        site, slug = daily_digest.list_series(source['url'])
        if site not in lists:
            try:
                lists[site] = daily_digest.read_list(site, current, cached_request)
            except Exception as exc:
                lists[site] = exc
        if isinstance(lists[site], Exception):
            raise RuntimeError(str(lists[site])[:300])
        return [item for item in lists[site] if item['slug'] == slug]
    def cached_request(endpoint):
        if endpoint not in feed_cache:
            feed_cache[endpoint] = requester(endpoint)
        return feed_cache[endpoint]
    for source in tables['sources']:
        manga = manga_by_id.get(source['manga_id'])
        if not manga or not source['enabled'] or source['kind'] == 'manual' or (mode == 'tracked' and not manga['tracked']) or not due(source, tables['logs'], current):
            continue
        try:
            existing = [row for row in tables['releases'] if row['source_id'] == source['id']]
            if source['kind'] == 'notifier':
                if notifier_snapshot is None and notifier_error is None:
                    try:
                        if notifier_loader is None:
                            raise ValueError('ยังไม่ได้ตั้ง Notifier Bridge')
                        notifier_snapshot = notifier_loader()
                    except ValueError as exc:
                        notifier_error = str(exc)[:300]
                    except Exception:
                        notifier_error = 'อ่าน Notifier Bridge ไม่สำเร็จ; ตรวจการเชื่อมต่อและการตั้งค่า'
                if notifier_error is not None:
                    raise ValueError(notifier_error)
                item = candidate(source, manga, *notifier_snapshot)
                # Imported releases retain IDs, chapter history and translation tasks.
                # Only a genuinely newer numeric chapter is appended; the old Notifier
                # remains the sole sender for this mirrored source.
                incoming = [item] if chapter_key(item['chapter']) > max(
                    (chapter_key(row['chapter']) for row in existing if row['lang'] == item['lang']),
                    default=(0, 0)) else []
                baseline = not existing
            else:
                listed = source['kind'] == 'daily_list'
                incoming = followed_releases(source) if listed else check_source(source, manga, cached_request)
                incoming, baseline = select_feed_updates(incoming, existing, source['checked'] is None, 'site_feed' if listed else source['kind'])
            new = 0
            for item in incoming:
                if item['lang'] not in ('RAW', 'ENG', 'TH'):
                    continue
                key = source['id'], item['external_id'], item['lang']
                if key in known:
                    continue
                release = {'id': next_release, 'source_id': source['id'], 'chapter': item['chapter'], 'title': item['title'], 'url': item['url'], 'published': item.get('published'), 'detected': current.isoformat(), 'lang': item['lang'], 'external_id': item['external_id']}
                tables['releases'].append(release)
                if item['lang'] == 'RAW' and manga['tracked']:
                    tables['translation_tasks'].append({'release_id': next_release, 'stage': 'RAW', 'updated': current.isoformat()})
                known.add(key)
                if source['kind'] != 'notifier' and notify_enabled and source['checked'] is not None and not baseline and manga['tracked']:
                    notify_ids.append(next_release)
                next_release += 1
                new += 1
            added += 0 if baseline else new
            source['status'] = 'ซิงก์จาก Notifier (ไม่ใช่การตรวจเว็บสด)' if source['kind'] == 'notifier' else WAITING[source['kind']] if source['kind'] in WAITING and not incoming else 'ปกติ'
            previous = next((row for row in reversed(tables['logs']) if row['source_id'] == source['id']), None)
            if baseline or new or (previous and previous['status'] == 'ผิดพลาด') or (source['kind'] in WAITING and source['checked'] is None and not incoming):
                message = ('เริ่มติดตามจากตอนล่าสุด %s รายการ; ไม่แจ้งย้อนหลัง' % new if baseline else
                           'ยังไม่พบเรื่องในหน้าฟีดล่าสุด; จะตรวจใหม่ตามรอบ' if source['status'] in WAITING.values() else
                           'เพิ่มตอนใหม่ %s รายการ' % new)
                tables['logs'].append({'id': next_log, 'source_id': source['id'], 'at': current.isoformat(), 'status': source['status'], 'message': message})
                next_log += 1
        except Exception as exc:
            source['status'] = 'ผิดพลาด'
            tables['logs'].append({'id': next_log, 'source_id': source['id'], 'at': current.isoformat(), 'status': 'ผิดพลาด', 'message': str(exc)[:400]})
            next_log += 1
        source['checked'] = current.isoformat()
        checked += 1
        if source['kind'] != 'daily_list':
            time.sleep(1)
    if checked:
        snapshot['exported_at'] = current.isoformat()
    enqueue(snapshot, notify_ids)
    return {'checked': checked, 'new': added}


def run_digest(env, webhook, snapshot, feed_cache):
    def feed_request(endpoint):
        # Reuse feed pages the metadata check already fetched in this run.
        if endpoint not in feed_cache:
            feed_cache[endpoint] = request_bytes(endpoint)
        return feed_cache[endpoint]
    return daily_digest.run(env, webhook, snapshot, store_url, request_bytes, feed_request)


def main():
    env = os.environ
    daily_webhook = env.get('MW_DISCORD_DAILY_WEBHOOK_URL', '').strip()
    test_daily = env.get('MW_DISCORD_DAILY_TEST', '').lower() == 'true'
    if test_daily:
        try:
            webhook_endpoint(daily_webhook)
        except ValueError:
            raise ValueError('MW_DISCORD_DAILY_WEBHOOK_URL ยังไม่ได้ตั้งหรือไม่ถูกต้องใน GitHub Actions Secrets') from None
    webhook = env.get('MW_DISCORD_WEBHOOK_URL', '').strip()
    test_discord = env.get('MW_DISCORD_TEST', '').lower() == 'true'
    if test_discord and not webhook:
        raise ValueError('ยังไม่ได้ตั้ง MW_DISCORD_WEBHOOK_URL ใน GitHub Actions Secrets')
    webhook_valid = False
    if webhook:
        try:
            webhook_endpoint(webhook)
            webhook_valid = True
        except ValueError:
            if test_discord:
                raise ValueError('Discord Webhook URL ไม่ถูกต้อง: ใส่ URL อย่างเดียวจาก Server Settings > Integrations > Webhooks') from None
    snapshot, sha = read_store(env)
    feed_cache = {}
    result = process_snapshot(snapshot, notify_enabled=bool(webhook), notifier_loader=lambda: read_notifier(env, request_bytes), feed_cache=feed_cache)
    if result['checked']:
        write_store(env, snapshot, sha)
    if webhook_valid:
        result['discord_sent'] = deliver_pending(env, webhook, snapshot, read_store, write_store, request_bytes)
    elif webhook:
        result['discord'] = 'invalid_webhook_secret; pending notifications retained'
    if test_discord:
        post_message(webhook, '🧪 MangaWatcher: ทดสอบการเชื่อมต่อ Discord สำเร็จ (ไม่มีข้อมูลตอนจำลอง)', request_bytes)
        result['discord_test'] = 'sent'
    if test_daily:
        post_message(daily_webhook, '🧪 MangaWatcher: ทดสอบช่องสรุปรายวันสำเร็จ (ไม่มีข้อมูลตอนจำลอง)', request_bytes)
        result['daily_test'] = 'sent'
    digest_failed = False
    if daily_webhook:
        try:
            webhook_endpoint(daily_webhook)
            result['daily_digest'] = run_digest(env, daily_webhook, snapshot, feed_cache)
        except Exception as exc:
            # Everything above is already saved; report the digest and mark the run failed.
            digest_failed = True
            result['daily_digest'] = {'error': str(exc)[:300]}
    print(json.dumps(result))
    if digest_failed:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
