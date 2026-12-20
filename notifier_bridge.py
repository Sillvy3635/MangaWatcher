"""Read-only bridge to the owner's existing Notifier snapshot (never fetch source sites)."""
import base64
import json
import re
import unicodedata
from urllib.parse import quote, urlsplit

PROVIDERS = {
    'en-thunderscans.com': ('thunder', '/comics/', 'ENG'),
    'vortexscans.org': ('vortex', '/series/', 'ENG'),
    'qimanga.com': ('qimanga', '/series/', 'ENG'),
    'page.kakao.com': ('kakao', '/content/', 'RAW'),
}
MAX_BYTES = 900_000


def series_identity(url):
    """Return provider, canonical host, slug/id and language; reject unknown hosts."""
    p = urlsplit(url)
    host = (p.hostname or '').removeprefix('www.')
    if p.scheme != 'https' or p.username or p.password or p.port not in (None, 443) or p.query or p.fragment or host not in PROVIDERS:
        raise ValueError('URL ไม่รองรับ Notifier Bridge')
    provider, prefix, lang = PROVIDERS[host]
    pattern = r'[0-9]+' if provider == 'kakao' else r'[a-z0-9-]+'
    match = re.fullmatch(re.escape(prefix) + '(' + pattern + ')/?', p.path)
    if not match:
        raise ValueError('ต้องใช้ URL หน้าเรื่องที่รองรับ')
    return provider, host, match[1], lang


def title_key(value):
    return unicodedata.normalize('NFKC', value).casefold().strip()


def read_notifier(env, requester):
    """Read list and tracker at the same commit using a separate read-only token."""
    token = env.get('MW_NOTIFIER_TOKEN', '').strip()
    if not token:
        raise ValueError('ยังไม่ได้ตั้ง Notifier Bridge Secret')
    owner, repo = env.get('MW_NOTIFIER_OWNER', 'Sillvy3635'), env.get('MW_NOTIFIER_REPO', 'manga-notifier')
    branch = env.get('MW_NOTIFIER_BRANCH', 'main')
    if not all(re.fullmatch(r'[A-Za-z0-9_.-]+', part) for part in (owner, repo)) or not branch:
        raise ValueError('การตั้งค่า Notifier Bridge ไม่ถูกต้อง')
    base = f'https://api.github.com/repos/{quote(owner, safe="")}/{quote(repo, safe="")}'

    def get(endpoint):
        status, raw = requester(endpoint, token=token)
        if status != 200:
            raise ValueError(f'อ่าน Notifier Bridge ไม่สำเร็จ (HTTP {status})')
        return json.loads(raw)

    head = get(base + '/commits/' + quote(branch, safe=''))
    sha = head.get('sha', '')
    if not re.fullmatch(r'[a-f0-9]{40}', sha):
        raise ValueError('ไม่พบ commit ของ Notifier')
    result = []
    for name in ('manga_list.json', 'manga_tracker.json'):
        info = get(base + '/contents/' + name + '?ref=' + sha)
        if info.get('encoding') != 'base64' or info.get('size', MAX_BYTES + 1) > MAX_BYTES:
            raise ValueError('ไฟล์ Notifier ไม่ถูกต้องหรือใหญ่เกินกำหนด')
        raw = base64.b64decode(info['content'])
        if len(raw) > MAX_BYTES:
            raise ValueError('ไฟล์ Notifier ใหญ่เกินกำหนด')
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise ValueError('ข้อมูล Notifier ไม่ถูกต้อง')
        result.append(value)
    return tuple(result)


def active_records(config, tracker):
    """Index only active list entries, not old keys left behind after URL changes."""
    result = {}
    for provider, rows in config.items():
        if not isinstance(rows, list):
            continue
        for row in rows:
            try:
                url = row.get('url') if isinstance(row, dict) else row
                ident = series_identity(url)
                if ident[0] != provider:
                    continue
                key = provider + ':' + ident[2]
                record = tracker.get(key)
                if not isinstance(record, dict) or series_identity(record.get('series_url', '')) != ident:
                    continue
                # A canonical duplicate is ambiguous if it refers to conflicting data.
                result[ident] = record
            except (ValueError, TypeError, AttributeError):
                continue
    return result


def candidate(source, manga, config, tracker):
    """Return one current record, only for a verified exact mapping. Suggest changed URLs."""
    ident = series_identity(source['url'])
    if ident[3] != source['lang']:
        raise ValueError('ภาษา Notifier Bridge ไม่ตรงกับเว็บไซต์')
    records = active_records(config, tracker)
    names = {title_key(x) for x in (manga['title'] + '|' + manga.get('aliases', '')).split('|') if x.strip()}
    record = records.get(ident)
    if record is None:
        matches = [(key, value) for key, value in records.items()
                   if key[0] == ident[0] and isinstance(value.get('title'), str) and title_key(value['title']) in names]
        if len(matches) == 1:
            # Never alter the URL or migrate identity automatically on title alone.
            raise ValueError('พบ URL ที่อาจเปลี่ยน: ' + str(matches[0][1]['series_url'])[:250] + ' (ยืนยันเรื่องก่อนแก้ URL)')
        if len(matches) > 1:
            raise ValueError('พบหลาย URL ที่ชื่อเหมือนกัน ต้องตรวจสอบด้วยตนเอง')
        raise ValueError('ไม่พบสถานะที่ตรงกับรายการติดตามปัจจุบันของ Notifier')
    label, title, url = record.get('chapter'), record.get('title'), record.get('chapter_url')
    if not all(isinstance(x, str) and x.strip() for x in (label, title, url)) or title_key(title) not in names:
        raise ValueError('ชื่อเรื่อง Notifier ไม่ตรงกัน กรุณาตรวจชื่อหรือ Alias')
    p = urlsplit(url)
    provider, host, slug, lang = ident
    patterns = {
        'thunder': '/' + re.escape(slug) + r'-chapter-[a-z0-9.-]+/?',
        'vortex': '/series/' + re.escape(slug) + r'/chapter-[a-z0-9.-]+/?',
        'qimanga': '/series/' + re.escape(slug) + r'/chapter-[a-z0-9.-]+/?',
        'kakao': '/content/' + re.escape(slug) + r'/viewer/[0-9]+/?',
    }
    if (p.scheme != 'https' or (p.hostname or '').removeprefix('www.') != host or p.username or p.password
            or p.port not in (None, 443) or p.query or p.fragment or not re.fullmatch(patterns[provider], p.path)):
        raise ValueError('ลิงก์ตอน Notifier ไม่ตรงกับเรื่อง')
    match = re.search(r'(?:\bchapter\s*|\bch\.?\s*)(\d+(?:\.\d+)?)\b', label, re.I)
    if not match:
        match = re.search(r'(\d+(?:\.\d+)?)\s*화\s*$', label)
    if not match or len(match[1]) > 20:
        raise ValueError('ไม่สามารถยืนยันเลขตอน Notifier ได้')
    from decimal import Decimal
    chapter = format(Decimal(match[1]).normalize(), 'f')
    return {'chapter': chapter, 'title': label[:500], 'url': 'https://' + host + p.path.rstrip('/'),
            'published': None, 'lang': lang, 'external_id': 'notifier:chapter:' + chapter}
