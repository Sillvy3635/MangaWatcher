"""Daily Discord digest of every chapter in the public Thunder and QiManga feeds.

MangaDex is read through its public API. Mgeko and Asura have no feed, so their public list
pages are read instead. These three are shown on the web pages only and never sent to Discord.

Collected entries live in their own private JSON file, so a digest problem can never
damage or conflict with the main MangaWatcher snapshot.
"""
import base64
from datetime import datetime, time as clock, timedelta, timezone
from decimal import Decimal
from html import unescape
import json
import re
import time
from urllib.parse import quote, urlencode, urlparse
import xml.etree.ElementTree as ET

from discord_notify import post_message
from server import chapter_key, date_iso, normalize
from site_feeds import QI_HOST, THUNDER_HOST, _title_key

BANGKOK = timezone(timedelta(hours=7))
CUTOFF_HOUR = 21
STATE_PATH = 'daily-digest.json'
MAX_BYTES = 900_000
MAX_THUNDER_PAGES = 40
MAX_MISSING_PAGES = 3
OVERLAP = timedelta(hours=2)
# Enough for the Today page's "yesterday" view; unsent Thunder and QiManga entries stay until the digest is out.
KEEP_ITEMS = timedelta(hours=48)
KEEP_NEW_SERIES = timedelta(days=120)
EMBED_LIMIT = 3800
SITES = {'thunder': 'Thunder Scans', 'qi': 'QiManga', 'mgeko': 'Mgeko', 'asura': 'Asura Scans', 'mangadex': 'MangaDex'}
DISCORD_SITES = ('thunder', 'qi')
MGEKO_HOST = 'www.mgeko.cc'
MGEKO_UPDATES = f'https://{MGEKO_HOST}/jumbo/manga/'
MGEKO_ADDED = f'https://{MGEKO_HOST}/browse-comics/?sort=recently_added'
MAX_MGEKO_PAGES = 5
MANGADEX_CHAPTERS = 'https://api.mangadex.org/chapter'
MANGADEX_PAGE = 100
MAX_MANGADEX_PAGES = 10
# MangaDex adds hundreds of chapters a day, so it must never crowd the other sites out of the file.
SOFT_BYTES = 800_000
KEEP_NEW_MANGADEX = timedelta(days=31)
ASURA_HOST = 'asurascans.com'
ASURA_LIST = f'https://{ASURA_HOST}/comics'
MANGADEX_SERIES = 'https://api.mangadex.org/manga'
COVER_BATCH = 50
MAX_COVER_BATCHES = 6
# Only cover links are kept; this worker never downloads an image. Thunder's feed has no covers.
COVER_HOSTS = {'asura': 'cdn.asurascans.com', 'qi': 'media.qimanga.com', 'mgeko': 'imgsrv5.com', 'mangadex': 'uploads.mangadex.org'}
# Mgeko only shows relative ages, which are too coarse to place anything older than a day.
FIRST_READ = timedelta(hours=24)
AGE_UNITS = {'s': 1, 'm': 60, 'h': 3600, 'd': 86400, 'w': 604800, 'mo': 2592000, 'y': 31536000}
THAI_MONTHS = ('ม.ค.', 'ก.พ.', 'มี.ค.', 'เม.ย.', 'พ.ค.', 'มิ.ย.', 'ก.ค.', 'ส.ค.', 'ก.ย.', 'ต.ค.', 'พ.ย.', 'ธ.ค.')
CHAPTER = re.compile(r'(.+)\b(?:Chapter|Ch\.?)\s*[:#]?\s*(\d+(?:\.\d+)?)(.*)', re.I)


def last_cutoff(now):
    local = now.astimezone(BANGKOK)
    cutoff = datetime.combine(local.date(), clock(CUTOFF_HOUR), BANGKOK)
    return (cutoff if cutoff <= local else cutoff - timedelta(days=1)).astimezone(timezone.utc)


def _when(value):
    return datetime.fromisoformat(value)


def new_state(now):
    return {'version': 1, 'started': last_cutoff(now).isoformat(), 'sent_until': last_cutoff(now).isoformat(),
            'watermarks': {}, 'gaps': [], 'items': {}}


def _endpoint(env, store_url):
    return store_url({**env, 'MW_DATA_PATH': env.get('MW_DIGEST_PATH') or STATE_PATH})


def read_state(env, now, store_url, requester):
    base, branch = _endpoint(env, store_url)
    status, raw = requester(base + '?ref=' + quote(branch), token=env['MW_DATA_TOKEN'])
    if status == 404:
        return new_state(now), None
    if status != 200:
        raise RuntimeError('อ่านข้อมูลสรุปรายวันไม่สำเร็จ (HTTP %s)' % status)
    file = json.loads(raw)
    if file.get('encoding') != 'base64' or not file.get('sha'):
        raise ValueError('ไฟล์สรุปรายวันไม่ถูกต้องหรือใหญ่เกินขนาด')
    state = json.loads(base64.b64decode(file['content']))
    if (not isinstance(state, dict) or state.get('version') != 1 or not isinstance(state.get('items'), dict)
            or not isinstance(state.get('watermarks'), dict) or not isinstance(state.get('gaps'), list)):
        raise ValueError('ไฟล์สรุปรายวันไม่ถูกต้อง')
    return state, file['sha']


def write_state(env, state, sha, store_url, requester):
    base, branch = _endpoint(env, store_url)
    content = json.dumps(state, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    if len(content) > MAX_BYTES:
        raise ValueError('ไฟล์สรุปรายวันใหญ่เกิน 900 KB')
    payload = {'message': 'MangaWatcher: daily digest state', 'branch': branch,
               'content': base64.b64encode(content).decode('ascii')}
    if sha:
        payload['sha'] = sha
    status, raw = requester(base, method='PUT', body=json.dumps(payload).encode('utf-8'), token=env['MW_DATA_TOKEN'], tries=1)
    if status not in (200, 201):
        raise RuntimeError('บันทึกข้อมูลสรุปรายวันไม่สำเร็จ (HTTP %s)' % status)
    return json.loads(raw)['content']['sha']


def _cover(site, value):
    """Return {'cover': link} for a plain image link on that site's own image host, else {}."""
    host = re.escape(COVER_HOSTS.get(site, ''))
    valid = host and isinstance(value, str) and len(value) <= 300 and '..' not in value and re.fullmatch(rf'https://{host}/[\w%./~-]+', value, re.ASCII)
    return {'cover': value} if valid else {}


def _cover_name(title):
    """Title part of a cover key; a novel uses the cover of the comic with the same title."""
    title = re.sub(r'\s*\[novel\]', '', title, flags=re.I)
    return _title_key(title) or title


def parse_feed(raw, site, now):
    """Return every chapter entry on the expected host; no title filtering."""
    if b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():
        raise ValueError('ไม่รองรับ XML DTD/entities')
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ValueError('ฟีด XML ไม่ถูกต้อง') from exc
    if root.tag != 'rss':
        raise ValueError('ไม่ใช่ RSS feed')
    host = THUNDER_HOST if site == 'thunder' else QI_HOST
    result = []
    for node in root.iter('item'):
        full = ' '.join((node.findtext('title') or '').split())
        link = urlparse((node.findtext('link') or '').strip())
        if not full or link.scheme != 'https' or link.netloc != host or re.search(r'[\s()<>\\]', link.path):
            continue
        match = CHAPTER.fullmatch(full)
        title = match[1].rstrip(' –—:-') if match else full
        path = link.path.rstrip('/')
        if site == 'thunder':
            slug = re.sub(r'-chapter-[^/]*$', '', path).strip('/')
        else:
            slug = path.split('/')[2] if path.startswith('/series/') else ''
        published = date_iso(node.findtext('pubDate')) or now.isoformat(timespec='seconds')
        image = node.find('enclosure')
        result.append({'site': site, 'title': (title or full)[:200], 'slug': slug[:200],
                       'chapter': normalize(match[2]) if match else '', 'url': 'https://' + host + path,
                       'premium': '(premium)' in full.casefold(), 'at': published, 'sent': False,
                       **_cover(site, image.get('url') if image is not None else None)})
    return result


def _age(text):
    """Turn '12m ago', '23 hours ago' or 'just now' into a timedelta; None if unknown."""
    text = text.casefold()
    if 'just now' in text:
        return timedelta(0)
    parts = re.findall(r'(\d+)\s*(mo|[smhdwy])[a-z]*', text)
    if 'ago' not in text or not parts:
        return None
    return timedelta(seconds=sum(int(count) * AGE_UNITS[unit] for count, unit in parts))


def _mgeko_items(raw, now, block, chapter_pattern):
    """Read title, chapter, link and age from one Mgeko list; fail loudly if the layout changed."""
    result = []
    for part in raw.decode('utf-8', 'replace').split(block)[1:]:
        series = re.search(r'href="/manga/([\w%.~-]+)/"', part)
        title = re.search(r'class="[^"]*\bnovel-title\b[^"]*"[^>]*>([^<]+)<', part)
        chapter = re.search(chapter_pattern, part)
        # Only the text around the age; descriptions could also contain the word "ago".
        age = _age(unescape(chapter['age'])) if chapter else None
        if not series or not title or age is None:
            continue
        number = re.match(r'\d+(?:[.-]\d+)?', chapter['number'].strip())
        path = chapter.groupdict().get('path') or f'/manga/{series[1]}/'
        image = re.search(r'<img\b[^>]*\ssrc="([^"]+)"', part)
        result.append({'site': 'mgeko', 'title': ' '.join(unescape(title[1]).split())[:200], 'slug': series[1][:200],
                       'chapter': normalize(number[0].replace('-', '.')) if number else '',
                       'url': f'https://{MGEKO_HOST}{path}', 'premium': False,
                       'at': (now - age).isoformat(timespec='seconds'), 'sent': False,
                       **_cover('mgeko', unescape(image[1]) if image else None)})
    if not result:
        raise ValueError('อ่านรายการจาก Mgeko ไม่ได้ หน้าเว็บอาจเปลี่ยนรูปแบบ')
    return result


def parse_mgeko_updates(raw, now):
    return _mgeko_items(raw, now, '<li class="entry', r'(?s)href="(?P<path>/reader/[\w%.~/-]+)">\s*Chapter\s*(?P<number>[^<]*)<.*?class="age">(?:<i[^>]*></i>)?(?P<age>[^<]*)<')


def parse_mgeko_added(raw, now):
    return _mgeko_items(raw, now, '<article class="comic-card', r'>\s*Ch\.\s*(?P<number>\d[\d.-]*)(?P<age>[^<]*)<')


def _astro(value):
    """Decode Astro's serialized props: [0, value], [1, list], or [0] for nothing."""
    if isinstance(value, list):
        if len(value) < 2:
            return None
        return [_astro(entry) for entry in value[1]] if value[0] == 1 else _astro(value[1])
    return {name: _astro(entry) for name, entry in value.items()} if isinstance(value, dict) else value


def parse_asura(raw, now):
    """Read the chapter list embedded in Asura's public list page; fail loudly if it changed."""
    island = re.search(r'<astro-island\b[^>]*\bcomponent-url="[^"]*/LatestUpdates\.[^"]*"[^>]*>', raw.decode('utf-8', 'replace'))
    props = re.search(r'\sprops="([^"]*)"', island[0]) if island else None
    try:
        chapters = _astro(json.loads(unescape(props[1])))['chapters'] if props else []
    except (ValueError, KeyError, TypeError):
        chapters = []
    result = []
    for entry in chapters if isinstance(chapters, list) else []:
        if not isinstance(entry, dict):
            continue
        title, slug, path, number = (entry.get(name) for name in ('comic_name', 'comic_slug', 'comic_public_url', 'number'))
        published, until = date_iso(entry.get('published_at')), date_iso(entry.get('early_access_until'))
        if (not title or not slug or not published or isinstance(number, bool) or not isinstance(number, (int, float))
                or not re.fullmatch(r'/comics/[\w%.~-]+', path or '')):
            continue
        # Early access ends on its own; a paid chapter without an end date stays locked.
        locked = _when(until) > now if until else bool(entry.get('is_premium'))
        result.append({'site': 'asura', 'title': ' '.join(title.split())[:200], 'slug': slug[:200], 'chapter': normalize(number),
                       'url': f'https://{ASURA_HOST}{path}/chapter/{normalize(number)}', 'premium': locked, 'at': published, 'sent': False,
                       **_cover('asura', entry.get('comic_cover'))})
    if not result:
        raise ValueError('อ่านรายการจาก Asura ไม่ได้ หน้าเว็บอาจเปลี่ยนรูปแบบ')
    return result


def parse_mangadex(raw, now):
    """Read one page of the newest English chapters, with their series included."""
    payload = json.loads(raw)
    if not isinstance(payload, dict) or payload.get('result') != 'ok' or not isinstance(payload.get('data'), list):
        raise ValueError('MangaDex API ไม่ส่งสถานะ ok')
    result = []
    for entry in payload['data']:
        chapter = entry['attributes']
        manga = next((link for link in entry['relationships'] if link['type'] == 'manga' and link.get('attributes')), None)
        published = date_iso(chapter.get('readableAt'))
        if not manga or not published or _when(published) > now or not re.fullmatch(r'[0-9a-f-]{36}', entry['id']):
            continue
        # Some empty maps arrive as [] from the API.
        main = manga['attributes'].get('title') or {}
        other = [name for name in manga['attributes'].get('altTitles') or [] if name]
        title = main.get('en') or next((name['en'] for name in other if name.get('en')), None) or next(iter(main.values()), '')
        if not title.strip():
            continue
        result.append({'site': 'mangadex', 'title': ' '.join(title.split())[:200], 'slug': manga['id'],
                       'chapter': normalize(chapter['chapter']) if chapter.get('chapter') else '',
                       'url': 'https://mangadex.org/chapter/' + entry['id'], 'premium': False, 'at': published, 'sent': False})
    return result


def list_series(url):
    """Return (site, slug) of an Asura or Mgeko series page; it is only matched, never fetched."""
    parsed = urlparse(url)
    path = parsed.path.rstrip('/')
    if parsed.scheme == 'https' and not (parsed.query or parsed.fragment):
        if parsed.netloc == ASURA_HOST and re.fullmatch(r'/comics/[a-z0-9-]+', path):
            return 'asura', re.sub(r'-[0-9a-f]{8}$', '', path.split('/')[2])
        if parsed.netloc in (MGEKO_HOST, 'mgeko.cc') and re.fullmatch(r'/manga/[\w.~-]+', path):
            return 'mgeko', path.split('/')[2]
    raise ValueError('ต้องใช้ URL หน้าเรื่องของ Asura หรือ Mgeko')


def read_list(site, now, requester):
    """Read the shared list pages of a site as releases for followed series."""
    pages = [ASURA_LIST] if site == 'asura' else [MGEKO_UPDATES, MGEKO_UPDATES + '?page=2']
    releases = {}
    for url in pages:
        status, raw = requester(url)
        if status != 200:
            raise RuntimeError('รายการ %s HTTP %s' % (SITES[site], status))
        for item in (parse_asura if site == 'asura' else parse_mgeko_updates)(raw, now):
            if item['chapter']:
                releases[_key(item)] = {'external_id': _key(item), 'slug': item['slug'], 'chapter': item['chapter'], 'url': item['url'],
                                        'title': '🔒 ตอนเสียเงิน' if item['premium'] else '', 'published': item['at'], 'lang': 'ENG'}
    return list(releases.values())


def _key(item):
    if item['site'] == 'asura':
        # Asura changes the code at the end of its series URLs from time to time.
        return f"asura:{item['slug']}:{item['chapter']}"
    # A chapter that later becomes free is a separate update from its paid early access.
    return item['url'] + ('|premium' if item['premium'] else '')


def fetch_site(site, since, now, requester, pause):
    """Read back to `since`. Return (items, reached `since`, error on a later page)."""
    items, oldest, missing = [], None, 0
    pages = {'thunder': MAX_THUNDER_PAGES, 'mgeko': MAX_MGEKO_PAGES, 'mangadex': MAX_MANGADEX_PAGES}.get(site, 1)
    for page in range(1, pages + 1):
        if site == 'qi':
            url = f'https://{QI_HOST}/rss.xml'
        elif site == 'mgeko':
            url = MGEKO_UPDATES + ('' if page == 1 else f'?page={page}')
        elif site == 'asura':
            url = ASURA_LIST
        elif site == 'mangadex':
            url = MANGADEX_CHAPTERS + '?' + urlencode([
                ('limit', MANGADEX_PAGE), ('offset', (page - 1) * MANGADEX_PAGE), ('translatedLanguage[]', 'en'),
                ('order[readableAt]', 'desc'), ('includes[]', 'manga'), ('includeFuturePublishAt', 0)])
        else:
            url = f'https://{THUNDER_HOST}/feed/' + ('' if page == 1 else f'?paged={page}')
        if page > 1:
            pause(1)
        status, raw = requester(url)
        if site == 'thunder' and status == 404 and page > 1 and missing + 1 < MAX_MISSING_PAGES:
            # Thunder answers 404 for a page whose posts are all hidden; later pages still work.
            missing += 1
            continue
        if status != 200:
            error = 'ฟีด %s HTTP %s' % (SITES[site], status)
            if page == 1:
                raise RuntimeError(error)
            return items, False, error
        missing = 0
        parser = {'mgeko': parse_mgeko_updates, 'asura': parse_asura, 'mangadex': parse_mangadex}.get(site)
        found = parser(raw, now) if parser else parse_feed(raw, site, now)
        items += found
        if site == 'mangadex' and not found:
            return items, page > 1, None if page > 1 else 'MangaDex ไม่ส่งรายการตอน'
        for item in found:
            oldest = item['at'] if oldest is None or _when(item['at']) < _when(oldest) else oldest
        if oldest and _when(oldest) <= since:
            return items, True, None
    return items, False, None


def _remember(known, item):
    key = item['site'] + ':' + (_title_key(item['title']) or item['title'])
    if key not in known or _when(item['at']) < _when(known[key]['at']):
        known[key] = {name: item[name] for name in ('site', 'title', 'slug', 'chapter', 'url', 'premium', 'at')}
    elif item['site'] == 'asura' and item['chapter'] == known[key]['chapter']:
        known[key].update(url=item['url'], premium=item['premium'])


def note_mgeko_added(state, now, requester):
    status, raw = requester(MGEKO_ADDED)
    if status != 200:
        raise RuntimeError('รายการเรื่องใหม่ Mgeko HTTP %s' % status)
    found = parse_mgeko_added(raw, now)
    note_covers(state, found)
    for item in found:
        _remember(state.setdefault('new_series', {}), item)


def note_new_series(state, items, now):
    """Remember a series when its opening chapter (0 or 1) appears; later chapters never qualify.

    Mgeko often adds many chapters at once, so its own "recently added" list decides instead.
    """
    known = state.setdefault('new_series', {})
    for item in items:
        if item['site'] == 'mgeko':
            continue
        if not item['chapter'] or chapter_key(item['chapter'])[0] == 0 or Decimal(item['chapter']) > 1:
            continue
        _remember(known, item)
    for key, item in list(known.items()):
        if now - _when(item['at']) > (KEEP_NEW_MANGADEX if item['site'] == 'mangadex' else KEEP_NEW_SERIES):
            del known[key]


def note_covers(state, items):
    """Move cover links out of the entries into one shared table keyed by site and title."""
    covers = state.setdefault('covers', {})
    for item in items:
        cover = item.pop('cover', None)
        if cover:
            covers[item['site'] + ':' + _cover_name(item['title'])] = cover


def note_mangadex_covers(state, followed, requester, pause):
    """Ask the MangaDex API for the covers still missing; chapter lists do not include them."""
    covers, missing = state.setdefault('covers', {}), {}
    entries = [(item['slug'], item['title']) for table in (state['items'], state['new_series'])
               for item in table.values() if item['site'] == 'mangadex']
    for slug, title in followed + entries:
        key = 'mangadex:' + _cover_name(title)
        if key not in covers and re.fullmatch(r'[0-9a-f-]{36}', slug):
            missing.setdefault(slug, set()).add(key)
    slugs = list(missing)[:COVER_BATCH * MAX_COVER_BATCHES]
    for start in range(0, len(slugs), COVER_BATCH):
        pause(1)
        batch = slugs[start:start + COVER_BATCH]
        status, raw = requester(MANGADEX_SERIES + '?' + urlencode([('limit', COVER_BATCH), ('includes[]', 'cover_art')] + [('ids[]', slug) for slug in batch]))
        if status != 200:
            raise RuntimeError('ปก MangaDex HTTP %s' % status)
        for manga in json.loads(raw)['data']:
            art = next((link['attributes'] for link in manga['relationships'] if link['type'] == 'cover_art' and link.get('attributes')), {})
            found = _cover('mangadex', f"https://{COVER_HOSTS['mangadex']}/covers/{manga['id']}/{art.get('fileName')}.256.jpg") if art.get('fileName') else {}
            for key in missing.get(manga['id'], ()) if found else ():
                covers[key] = found['cover']


def prune_covers(state, names):
    """Keep covers only for titles still listed or tracked."""
    wanted = {_cover_name(item['title']) for table in (state['items'], state['new_series']) for item in table.values()} | set(names)
    state['covers'] = {key: url for key, url in state.setdefault('covers', {}).items() if key.split(':', 1)[1] in wanted}


def tracked_mangadex(snapshot):
    """Return (series id, title) of tracked series that have a MangaDex source."""
    titles = {row['id']: row['title'] for row in snapshot['tables']['manga'] if row['tracked']}
    found = []
    for source in snapshot['tables']['sources']:
        match = re.match(r'https://(?:www\.)?mangadex\.org/title/([0-9a-f-]{36})(?:/|$)', source['url'], re.I)
        if match and source['manga_id'] in titles:
            found.append((match[1].lower(), titles[source['manga_id']]))
    return found


def trim_mangadex(state):
    """Drop the oldest MangaDex entries when the file nears its limit; return how many."""
    def size(value):
        return len(json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))
    excess, dropped = size(state) - SOFT_BYTES, 0
    for table in (state['items'], state['new_series']):
        for key, item in sorted(table.items(), key=lambda pair: _when(pair[1]['at'])):
            if excess <= 0:
                return dropped
            if item['site'] == 'mangadex':
                excess -= size({key: item})
                del table[key]
                dropped += 1
    return dropped


def collect(state, now, requester, pause=time.sleep, names=(), followed=()):
    """Merge unseen feed entries. One failing site does not block the other."""
    added, errors = 0, {}
    started = _when(state['started'])
    try:
        note_mgeko_added(state, now, requester)
    except Exception as exc:
        errors['mgeko_added'] = str(exc)[:200]
    pause(1)
    note_new_series(state, state['items'].values(), now)
    for site in SITES:
        mark = state['watermarks'].get(site)
        since = max(started, _when(mark) - OVERLAP) if mark else started
        if site in ('mgeko', 'mangadex') and not mark:
            since = max(started, now - FIRST_READ)
        try:
            found, complete, error = fetch_site(site, since, now, requester, pause)
        except Exception as exc:
            errors[site] = str(exc)[:200]
            continue
        note_covers(state, found)
        note_new_series(state, found, now)
        for item in found:
            key = _key(item)
            if _when(item['at']) > since and key not in state['items']:
                state['items'][key] = item
                added += 1
            elif site == 'asura' and key in state['items']:
                state['items'][key].update(url=item['url'], premium=item['premium'])
        if error:
            # Keep the old watermark, so the next run reads the missing pages again.
            errors[site] = error
            continue
        if not complete and site in DISCORD_SITES and site not in state['gaps']:
            state['gaps'].append(site)
        state['watermarks'][site] = now.isoformat(timespec='seconds')
    for key, item in list(state['items'].items()):
        web_only = item['site'] not in DISCORD_SITES
        if (item['sent'] or web_only) and now - _when(item['at']) > KEEP_ITEMS:
            del state['items'][key]
    try:
        note_mangadex_covers(state, list(followed), requester, pause)
    except Exception as exc:
        # A missing cover only leaves the placeholder icon.
        errors['mangadex_covers'] = str(exc)[:200]
    prune_covers(state, names)
    if trim_mangadex(state):
        errors['size'] = 'ไฟล์ใกล้เต็ม จึงตัดรายการ MangaDex ที่เก่าที่สุดออก'
        prune_covers(state, names)
    return added, errors


def tracked_index(snapshot):
    tables = snapshot['tables']
    tracked = {row['id']: row for row in tables['manga'] if row['tracked']}
    names = {_title_key(name) for row in tracked.values()
             for name in (row['title'] + '|' + (row.get('aliases') or '')).split('|') if _title_key(name)}
    slugs = set()
    for source in tables['sources']:
        parsed = urlparse(source['url'])
        site = {THUNDER_HOST: 'thunder', QI_HOST: 'qi'}.get(parsed.hostname)
        if site and source['manga_id'] in tracked:
            slugs.add((site, parsed.path.rstrip('/').split('/')[-1]))
    return names, slugs


def _escape(value):
    return re.sub(r'([\\*_~`|\[\]()<>#])', r'\\\1', value)


def chapter_ranges(chapters):
    """Collapse consecutive whole chapters: 486, 487, 488 -> 486–488."""
    ordered = sorted(set(chapters), key=Decimal)
    runs = []
    for value in ordered:
        if runs and '.' not in value and '.' not in runs[-1][1] and Decimal(value) == Decimal(runs[-1][1]) + 1:
            runs[-1][1] = value
        else:
            runs.append([value, value])
    return ', '.join(a if a == b else f'{a}–{b}' for a, b in runs)


def digest_lines(items, snapshot):
    """Return (site, line, keys): tracked series first, then the newest updates."""
    names, slugs = tracked_index(snapshot)
    groups = {}
    for key, item in items:
        groups.setdefault((item['site'], _title_key(item['title']) or item['title']), []).append((key, item))
    rows = []
    for (site, name), members in groups.items():
        star = name in names or any((site, item['slug']) in slugs for _, item in members)
        newest = max((item for _, item in members), key=lambda item: (_when(item['at']), Decimal(item['chapter'] or 0)))
        free = [item['chapter'] for _, item in members if item['chapter'] and not item['premium']]
        paid = [item['chapter'] for _, item in members if item['chapter'] and item['premium'] and item['chapter'] not in free]
        parts = ([chapter_ranges(free)] if free else []) + (['🔒 ' + chapter_ranges(paid)] if paid else [])
        label = 'ตอน ' + ', '.join(parts) if parts else 'อัปเดต'
        title = _escape(newest['title'])
        line = ('⭐ **' + title + '**' if star else '• ' + title) + f" — [{label[:200]}]({newest['url']})"
        rows.append((list(SITES).index(site), not star, -_when(newest['at']).timestamp(), site, line, [key for key, _ in members]))
    return [(site, line, keys) for *_, site, line, keys in sorted(rows, key=lambda row: row[:3])]


def build_messages(state, snapshot, cutoff, errors):
    items = [(key, item) for key, item in state['items'].items() if item['site'] in DISCORD_SITES and not item['sent'] and _when(item['at']) <= cutoff]
    if not items:
        return []
    rows = digest_lines(items, snapshot)
    local = cutoff.astimezone(BANGKOK)
    title = f'📅 อัปเดตวันที่ {local.day} {THAI_MONTHS[local.month - 1]} {local.year}'
    counts = ' · '.join(f'{SITES[s]} {sum(site == s for site, _, _ in rows)} เรื่อง' for s in DISCORD_SITES)
    intro = [counts + ' · ⭐ = เรื่องที่ติดตาม · 🔒 = ตอนเสียเงิน']
    unsure = [SITES[site] for site in DISCORD_SITES if site in errors or site in state['gaps']]
    if unsure:
        intro.append('⚠️ อ่านฟีดได้ไม่ครบ รายการอาจขาด: ' + ', '.join(unsure))
    chunks, lines, keys, heading = [], intro, [], None
    for site, line, members in rows:
        extra = [] if site == heading else ['', f'__**{SITES[site]}**__']
        if len('\n'.join(lines + extra + [line])) > EMBED_LIMIT:
            chunks.append((lines, keys))
            lines, keys, extra = [], [], [f'__**{SITES[site]}**__']
        lines = lines + extra + [line]
        keys = keys + members
        heading = site
    chunks.append((lines, keys))
    total = len(chunks)
    return [({'title': title + (f' ({n}/{total})' if total > 1 else ''), 'description': '\n'.join(text), 'color': 3447003}, used)
            for n, (text, used) in enumerate(chunks, 1)]


def run(env, webhook, snapshot, store_url, requester, feed_requester=None, now=None, pause=time.sleep):
    """Collect on every run; send once after each 21:00 Bangkok cutoff.

    Each message is acknowledged separately, so a failed send resumes with what is left.
    A crash between a send and its acknowledgement can repeat that one message.
    """
    now = now or datetime.now(timezone.utc)
    state, sha = read_state(env, now, store_url, requester)
    added, errors = collect(state, now, feed_requester or requester, pause, tracked_index(snapshot)[0], tracked_mangadex(snapshot))
    cutoff = last_cutoff(now)
    messages = build_messages(state, snapshot, cutoff, errors) if _when(state['sent_until']) < cutoff else []
    result = {'collected': added, 'messages': len(messages)}
    if errors:
        result['errors'] = errors
    if _when(state['sent_until']) < cutoff and not messages and not any(site in errors for site in DISCORD_SITES):
        state['sent_until'] = cutoff.isoformat()
    # Save before sending, so collected entries survive a Discord failure.
    sha = write_state(env, state, sha, store_url, requester)
    for number, (embed, keys) in enumerate(messages, 1):
        post_message(webhook, '', requester, pause, embeds=[embed])
        for key in keys:
            state['items'][key]['sent'] = True
        if number == len(messages):
            state['sent_until'] = cutoff.isoformat()
            state['gaps'] = []
        sha = write_state(env, state, sha, store_url, requester)
        if number < len(messages):
            pause(1)
    return result
