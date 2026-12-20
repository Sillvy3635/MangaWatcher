import base64
import copy
import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from cloud_worker import process_snapshot
from discord_notify import pending_ids
from notifier_bridge import candidate, read_notifier, series_identity

URL = 'https://page.kakao.com/content/123/'
MOMENT = datetime(2026, 12, 20, tzinfo=timezone.utc)


def fixture(chapter=2, url=URL):
    ident = series_identity(url)
    provider, host, slug, _lang = ident
    return ({provider: [{'url': url}]}, {provider + ':' + slug: {
        'title': 'Example', 'chapter': f'Example {chapter}화',
        'series_url': url, 'chapter_url': f'https://{host}/content/{slug}/viewer/{100 + chapter}',
    }})


def snapshot():
    return {'schema_version': 2, 'exported_at': '', 'tables': {
        'manga': [{'id': 1, 'title': 'Example', 'aliases': '', 'tracked': 1}],
        'sources': [{'id': 10, 'manga_id': 1, 'name': 'Kakao Page', 'url': URL, 'kind': 'notifier',
                     'lang': 'RAW', 'interval': 60, 'enabled': 1, 'checked': None, 'status': 'รอซิงก์'}],
        'releases': [{'id': 5, 'source_id': 10, 'chapter': '1', 'title': 'Example 1화',
                      'url': 'https://page.kakao.com/content/123/viewer/101', 'lang': 'RAW',
                      'detected': '2026-11-20T00:00:00Z', 'published': None, 'external_id': 'old-1'}],
        'translation_tasks': [{'release_id': 5, 'stage': 'PUBLISHED', 'updated': '2026-11-20T00:00:00Z'}],
        'logs': [], 'settings': [{'key': 'refresh_mode', 'value': 'tracked'}]
    }}


class NotifierBridgeTests(unittest.TestCase):
    def test_sync_preserves_existing_history_no_discord_and_no_repeat(self):
        data = snapshot()
        before = copy.deepcopy(data['tables']['releases'][0])
        loader_calls = []
        def load():
            loader_calls.append(True)
            return fixture(2)
        def forbidden(*_a, **_k):
            self.fail('must not request any external site')
        with patch('cloud_worker.time.sleep'):
            one = process_snapshot(data, forbidden, MOMENT, True, load)
            two = process_snapshot(data, forbidden, MOMENT + timedelta(minutes=61), True, load)
        self.assertEqual(one, {'checked': 1, 'new': 1})
        self.assertEqual(two, {'checked': 1, 'new': 0})
        self.assertEqual(data['tables']['releases'][0], before)
        self.assertEqual([r['chapter'] for r in data['tables']['releases']], ['1', '2'])
        self.assertEqual(data['tables']['translation_tasks'][0]['stage'], 'PUBLISHED')
        self.assertEqual(pending_ids(data), [])
        self.assertEqual(len(loader_calls), 2)

    def test_shared_snapshot_and_missing_token_no_network(self):
        data = snapshot()
        data['tables']['sources'].append({**data['tables']['sources'][0], 'id': 11})
        calls = []
        def loader():
            calls.append(True)
            raise ValueError('ยังไม่ได้ตั้ง Notifier Bridge Secret')
        with patch('cloud_worker.time.sleep'):
            result = process_snapshot(data, current=MOMENT, notifier_loader=loader)
        self.assertEqual(result, {'checked': 2, 'new': 0})
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(data['tables']['releases']), 1)
        self.assertTrue(all(row['status'] == 'ผิดพลาด' for row in data['tables']['sources']))

    def test_url_change_is_suggested_not_applied_and_history_retained(self):
        data = snapshot()
        before = copy.deepcopy(data['tables']['releases'])
        # Do not auto-rebind even when there is a unique title.
        with patch('cloud_worker.time.sleep'):
            process_snapshot(data, current=MOMENT, notifier_loader=lambda: fixture(2, 'https://page.kakao.com/content/456/'))
        self.assertEqual(data['tables']['sources'][0]['url'], URL)
        self.assertEqual(data['tables']['releases'], before)
        self.assertIn('พบ URL ที่อาจเปลี่ยน', data['tables']['logs'][-1]['message'])

    def test_inactive_archive_and_wrong_chapter_url_rejected(self):
        data = snapshot()
        source, manga = data['tables']['sources'][0], data['tables']['manga'][0]
        config, tracker = fixture()
        with self.assertRaises(ValueError):
            candidate(source, manga, {}, tracker)
        tracker['kakao:123']['chapter_url'] = 'https://page.kakao.com/content/456/viewer/102'
        with self.assertRaises(ValueError):
            candidate(source, manga, config, tracker)
        for url in ('https://asurascans.com/comics/example', 'https://page.kakao.com.evil.test/content/123',
                    'https://page.kakao.com@evil.test/content/123', 'https://page.kakao.com/content/123?x=1'):
            with self.assertRaises(ValueError):
                series_identity(url)

    def test_read_exact_same_commit_read_only(self):
        config, tracker = fixture()
        calls = []
        sha = 'a' * 40
        def request(endpoint, **kwargs):
            calls.append(endpoint)
            self.assertEqual(kwargs, {'token': 'test-only'})
            if '/commits/' in endpoint:
                return 200, json.dumps({'sha': sha}).encode()
            self.assertTrue(endpoint.endswith('?ref=' + sha))
            raw = json.dumps(config if 'manga_list' in endpoint else tracker).encode()
            return 200, json.dumps({'encoding': 'base64', 'size': len(raw), 'content': base64.b64encode(raw).decode()}).encode()
        self.assertEqual(read_notifier({'MW_NOTIFIER_TOKEN': 'test-only'}, request), (config, tracker))
        self.assertEqual(len(calls), 3)
        with self.assertRaises(ValueError):
            read_notifier({}, request)
        self.assertEqual(len(calls), 3)


if __name__ == '__main__':
    unittest.main()
