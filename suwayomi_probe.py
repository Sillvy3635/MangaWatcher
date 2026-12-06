"""Inspect Suwayomi extension and stored chapter metadata for MangaWatcher."""

import argparse
import base64
import json
import os
import re
import time
from urllib.parse import urlsplit

from cloud_worker import MAX_BYTES, USER_AGENT, PinnedHTTPS, public_endpoint


EXTENSION_QUERY = """
query MangaWatcherExtension($package: String!) {
  extension(pkgName: $package) {
    pkgName name versionName isInstalled isObsolete
    source { nodes { id name lang supportsLatest } }
  }
}
"""

MANGA_QUERY = """
query MangaWatcherStoredChapters($id: Int!) {
  manga(id: $id) {
    id sourceId chaptersLastFetchedAt
    chapters { totalCount }
  }
  chapters(condition: { mangaId: $id }, first: 1,
           order: [{ by: CHAPTER_NUMBER, byType: DESC }]) {
    nodes { id name chapterNumber uploadDate }
  }
}
"""


def graphql(origin, username, password, query, variables):
    if not origin:
        raise ValueError('ยังไม่ตั้ง MW_SUWAYOMI_ORIGIN')
    if not username or not password or ':' in username:
        raise ValueError('ตั้งค่า Basic Auth ของ Suwayomi ให้ครบ')
    parts = urlsplit(origin)
    if parts.path not in ('', '/') or parts.query or parts.fragment:
        raise ValueError('ใช้ URL ต้นทางของ Suwayomi โดยไม่มี path, query หรือ fragment')
    _, host, address = public_endpoint(origin)
    auth = base64.b64encode(f'{username}:{password}'.encode()).decode('ascii')
    body = json.dumps({'query': query, 'variables': variables}).encode()
    for attempt in range(3):
        conn = PinnedHTTPS(host, address)
        try:
            conn.request('POST', '/api/graphql', body=body, headers={
                'Host': host,
                'Authorization': 'Basic ' + auth,
                'Content-Type': 'application/json',
                'Accept': 'application/json',
                'User-Agent': USER_AGENT,
            })
            response = conn.getresponse()
            status = response.status
            retry_after = response.getheader('Retry-After') if status == 429 else None
            raw = response.read(MAX_BYTES + 1)
        finally:
            conn.close()
        if len(raw) > MAX_BYTES:
            raise ValueError('ข้อมูล Suwayomi เกินขนาดที่รองรับ')
        if status in (429, 500, 502, 503, 504) and attempt < 2:
            delay = min(10, max(1, int(retry_after))) if isinstance(retry_after, str) and retry_after.isdecimal() else 2 ** attempt
            time.sleep(delay)
            continue
        if status != 200:
            raise ValueError(f'Suwayomi ตอบ HTTP {status}')
        break
    try:
        payload = json.loads(raw)
    except (ValueError, UnicodeError):
        raise ValueError('Suwayomi ส่งข้อมูลที่ไม่ใช่ JSON') from None
    if not isinstance(payload, dict) or payload.get('errors') or not isinstance(payload.get('data'), dict):
        raise ValueError('Suwayomi ตอบ GraphQL error หรือไม่มีข้อมูล')
    return payload['data']


def inspect_extension(query, package, manga_id=None):
    if not isinstance(package, str) or len(package) > 200 or not re.fullmatch(
            r'[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+', package):
        raise ValueError('package ของ Extension ไม่ถูกต้อง')
    extension = query(EXTENSION_QUERY, {'package': package}).get('extension')
    if not isinstance(extension, dict) or extension.get('pkgName') != package:
        raise ValueError('Suwayomi ไม่คืน Extension ตาม package ที่ระบุ')
    source_list = extension.get('source')
    sources = source_list.get('nodes') if isinstance(source_list, dict) else None
    if not isinstance(sources, list) or any(not isinstance(source, dict) or not isinstance(source.get('id'), str) for source in sources):
        raise ValueError('Suwayomi ไม่คืนรายการแหล่งของ Extension')
    result = {'extension': extension}
    if manga_id is None:
        return result
    if not extension.get('isInstalled') or extension.get('isObsolete'):
        raise ValueError('Extension ต้องติดตั้งและอยู่ในสถานะใช้งานได้ก่อนตรวจตอน')
    response = query(MANGA_QUERY, {'id': manga_id})
    manga = response.get('manga')
    if not isinstance(manga, dict) or manga.get('id') != manga_id:
        raise ValueError('Suwayomi ไม่คืนเรื่องตาม Manga ID ที่ระบุ')
    if manga.get('sourceId') not in {source['id'] for source in sources}:
        raise ValueError('Manga ID นี้เป็นของแหล่งอื่น')
    chapter_list = manga.get('chapters')
    chapter_count = chapter_list.get('totalCount') if isinstance(chapter_list, dict) else None
    if type(chapter_count) is not int or chapter_count < 0:
        raise ValueError('Suwayomi ไม่คืนจำนวนตอนที่บันทึกไว้')
    result['manga'] = {'id': manga_id, 'sourceId': manga['sourceId'],
                       'stored_chapter_count': chapter_count,
                       'chapters_last_fetched_at': manga.get('chaptersLastFetchedAt')}
    latest_list = response.get('chapters')
    latest = latest_list.get('nodes') if isinstance(latest_list, dict) else None
    if not isinstance(latest, list) or len(latest) > 1:
        raise ValueError('Suwayomi ไม่คืนตัวอย่างตอนที่บันทึกไว้')
    result['latest_cached_chapter'] = latest[0] if latest else None
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--package', default=os.environ.get('MW_SUWAYOMI_PACKAGE'), help='Suwayomi extension package')
    parser.add_argument('--manga-id', type=int, default=os.environ.get('MW_SUWAYOMI_MANGA_ID') or None)
    parser.add_argument('--summary', action='store_true', help='Hide source and title details in public CI logs')
    args = parser.parse_args()
    if not args.package:
        parser.error('ระบุ --package หรือ MW_SUWAYOMI_PACKAGE')
    if args.manga_id is not None and not 0 < args.manga_id <= 2_147_483_647:
        parser.error('Manga ID ต้องเป็นจำนวนเต็มบวกขนาด 32 บิต')

    def query(document, variables):
        return graphql(
            os.environ.get('MW_SUWAYOMI_ORIGIN', ''),
            os.environ.get('MW_SUWAYOMI_USERNAME', ''),
            os.environ.get('MW_SUWAYOMI_PASSWORD', ''),
            document, variables,
        )

    try:
        result = inspect_extension(query, args.package, args.manga_id)
    except ValueError as error:
        parser.exit(1, f'{error}\n')
    except (OSError, RuntimeError):
        parser.exit(1, 'เชื่อมต่อ Suwayomi ไม่สำเร็จ ตรวจสอบ HTTPS และการเข้าถึงจาก runner\n')
    if args.summary:
        extension = result['extension']
        manga = result.get('manga')
        result = {
            'installed': extension['isInstalled'],
            'obsolete': extension['isObsolete'],
            'source_count': len(extension['source']['nodes']),
            'stored_chapter_count': manga['stored_chapter_count'] if manga else None,
        }
    print(json.dumps(result, ensure_ascii=True))


if __name__ == '__main__':
    main()
