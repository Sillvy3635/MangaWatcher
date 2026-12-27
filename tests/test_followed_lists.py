import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import cloud_worker as worker
import daily_digest as dd
from discord_notify import message, pending_ids
from test_daily_digest import asura_page, mgeko_updates

NOW = datetime(2026, 12, 27, 3, 0, tzinfo=timezone.utc)
ASURA = 'https://asurascans.com/comics/demons-way'
MGEKO = 'https://www.mgeko.cc/manga/ab12-hero'


def snapshot(*urls):
    return {'schema_version': 2, 'tables': {
        'manga': [{'id': n, 'title': f'Title {n}', 'aliases': '', 'tracked': 1} for n, _ in enumerate(urls, 1)],
        'sources': [{'id': n, 'manga_id': n, 'name': 'S', 'url': url, 'kind': 'daily_list', 'lang': 'ENG', 'interval': 60, 'enabled': 1,
                     'checked': None, 'status': ''} for n, url in enumerate(urls, 1)],
        'releases': [], 'translation_tasks': [], 'logs': [], 'settings': [{'key': 'refresh_mode', 'value': 'tracked'}]}}


class FollowedListTests(unittest.TestCase):
    def setUp(self):
        self.fetched = []
        self.asura = asura_page(('Demon', 'demons-way', '6e0e08db', 78, NOW - timedelta(days=7), {}), ('Demon', 'demons-way', '6e0e08db', 77, NOW - timedelta(days=9), {}),
                                ('Other', 'demons-way-2', '6e0e08db', 5, NOW, {}))
        self.mgeko = mgeko_updates(('Hero', 'ab12-hero', '19-2', '1h ago'))

    def request(self, url):
        self.fetched.append(url)
        page = self.asura if url == dd.ASURA_LIST else self.mgeko
        return (403, b'') if page is None else (200, page)

    def run_at(self, data, hours):
        with patch.object(worker.time, 'sleep'):
            return worker.process_snapshot(data, self.request, NOW + timedelta(hours=hours), notify_enabled=True)

    def test_first_check_is_a_silent_baseline_then_new_chapters_are_queued_once(self):
        data = snapshot(ASURA, MGEKO)
        self.run_at(data, 0)
        self.assertEqual([(r['source_id'], r['chapter']) for r in data['tables']['releases']], [(1, '78'), (2, '19.2')])
        self.assertEqual(pending_ids(data), [])
        # The site changed its link code; only the new chapter may be announced.
        early = {'early_access_until': (NOW + timedelta(hours=9)).isoformat()}
        self.asura = asura_page(('Demon', 'demons-way', 'aaaa1111', 79, NOW + timedelta(hours=1), early), ('Demon', 'demons-way', 'aaaa1111', 78, NOW - timedelta(days=7), {}))
        self.mgeko = mgeko_updates(('Hero', 'ab12-hero', '20', '5m ago'))
        self.run_at(data, 2)
        self.assertEqual(pending_ids(data), [2 + 1, 2 + 2])
        text, _ = message(data, pending_ids(data))
        self.assertIn('Title 1 — ตอน 79 🔒 (ENG, S)\nhttps://asurascans.com/comics/demons-way-aaaa1111/chapter/79', text)
        self.assertIn('Title 2 — ตอน 20 (ENG, S)', text)
        self.run_at(data, 4)
        self.assertEqual(len(pending_ids(data)), 2)

    def test_many_followed_series_share_one_read_even_when_blocked(self):
        for blocked in (False, True):
            self.fetched = []
            if blocked:
                self.asura = None
            data = snapshot(ASURA, 'https://asurascans.com/comics/demons-way-2-6e0e08db', 'https://asurascans.com/comics/absent')
            self.run_at(data, 0)
            self.assertEqual(self.fetched, [dd.ASURA_LIST])
            self.assertEqual([s['status'] for s in data['tables']['sources']],
                             ['ผิดพลาด'] * 3 if blocked else ['ปกติ', 'ปกติ', 'รอตอนใหม่ในรายการเว็บ'])

    def test_unfollowed_series_is_not_announced(self):
        data = snapshot(ASURA)
        self.run_at(data, 0)
        data['tables']['manga'][0]['tracked'] = 0
        self.asura = asura_page(('Demon', 'demons-way', '6e0e08db', 79, NOW, {}))
        self.run_at(data, 2)
        self.assertEqual(pending_ids(data), [])

    def test_qimanga_slug_with_an_apostrophe_is_supported(self):
        source = {'url': "https://qimanga.com/series/demon's-b", 'lang': 'ENG', 'manga_title': "Demon's B", 'aliases': ''}
        raw = b"<rss><channel><item><title>Demon's B - Chapter 4</title><link>https://qimanga.com/series/demon's-b/chapter-4</link></item></channel></rss>"
        self.assertEqual([item['chapter'] for item in worker.parse_site_feed(raw, source, worker.rss_parse)], ['4'])

    def test_only_series_pages_of_the_two_sites_are_accepted(self):
        self.assertEqual(dd.list_series(ASURA + '-6e0e08db'), ('asura', 'demons-way'))
        self.assertEqual(dd.list_series(MGEKO + '/'), ('mgeko', 'ab12-hero'))
        for url in ('https://evil.test/comics/a', 'http://asurascans.com/comics/a', 'https://asurascans.com/api/x', ASURA + '?a=1'):
            with self.assertRaises(ValueError):
                dd.list_series(url)


if __name__ == '__main__':
    unittest.main()
