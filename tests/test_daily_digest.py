import base64
import copy
import json
import os
import re
import unittest
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from unittest.mock import patch
from urllib.parse import parse_qsl
from xml.sax.saxutils import escape

import cloud_worker
import daily_digest as dd

UTC = timezone.utc
WEBHOOK = 'https://discord.com/api/webhooks/123456789/DAILY_token-1'
ENV = {'MW_DATA_OWNER': 'o', 'MW_DATA_REPO': 'r', 'MW_DATA_TOKEN': 't'}
BEFORE = datetime(2026, 12, 26, 13, 0, tzinfo=UTC)   # 20:00 Bangkok
AFTER = datetime(2026, 12, 26, 14, 10, tzinfo=UTC)   # 21:10 Bangkok


def rss(*entries):
    return ('<rss><channel><title>site</title>' + ''.join(
        f'<item><title>{escape(title)}</title><link>{escape(link)}</link><pubDate>{format_datetime(at)}</pubDate></item>'
        for title, link, at in entries) + '</channel></rss>').encode()


def thunder(title, slug, chapter, at):
    return (f'{title} Chapter {chapter}', f'https://en-thunderscans.com/{slug}-chapter-{chapter}/?utm_source=rss', at)


def qi(title, slug, chapter, at, premium=False):
    return (f'{title} – Chapter {chapter}' + (' (Premium)' if premium else ''), f'https://qimanga.com/series/{slug}/chapter-{chapter}', at)


def mgeko_updates(*entries):
    """Same markup as the public /jumbo/manga/ list."""
    return ('<ul id="feed">' + ''.join(
        f'<li class="entry novel-item">\n<a class="poster" href="/manga/{slug}/" aria-label="{escape(title)}"></a>'
        f'<a class="bookname novel-title" title="x" href="/manga/{slug}/">{escape(title)}</a>'
        f'<a class="read chapter-title" href="/reader/en/{slug}-chapter-{chapter}-eng-li/">Chapter {chapter}<svg></svg>\n</a>\n'
        f'<span class="age"><i class="far fa-clock"></i>{age}</span></li>' for title, slug, chapter, age in entries) + '</ul>').encode()


def mgeko_added(*entries):
    """Same markup as the public "recently added" list."""
    return ('<div id="books">' + ''.join(
        f'<article class="comic-card novel-item"><a class="book" href="/manga/{slug}/" title="x">'
        f'<span class="name comic-card__title novel-title">{escape(title)}</span><span class="meta"><span class="dot "></span>{meta}</span>'
        f'<span class="desc">A hero 3 years ago</span></a></article>' for title, slug, meta in entries) + '</div>').encode()


def asura_page(*entries):
    """Same embedded data shape as the public /comics page: (title, slug, code, chapter, at, extra)."""
    def pack(value):
        return [1, [pack(v) for v in value]] if isinstance(value, list) else [0, {k: pack(v) for k, v in value.items()}] if isinstance(value, dict) else [0] if value is None else [0, value]
    rows = [{'number': chapter, 'name': str(chapter), 'published_at': at.strftime('%Y-%m-%dT%H:%M:%S.12345Z'), 'comic_name': title, 'comic_slug': slug,
             'comic_public_url': f'/comics/{slug}-{code}', 'is_premium': False, 'early_access_until': None, **extra} for title, slug, code, chapter, at, extra in entries]
    props = escape(json.dumps({'chapters': pack(rows), 'mode': [0, 'comics']}), {'"': '&quot;'})
    return ('<astro-island uid="a" component-url="/_astro/Other.x.js" props="{}"></astro-island>'
            f'<astro-island uid="b" component-url="/_astro/LatestUpdates.CRR.js" props="{props}" ssr></astro-island>').encode()


def dex_id(number):
    return f'{number:08x}-0000-4000-8000-000000000000'


def mangadex(*entries):
    """Same shape as GET /chapter?includes[]=manga: (id, manga id, titles, alt titles, chapter, at)."""
    return json.dumps({'result': 'ok', 'data': [
        {'id': dex_id(n), 'type': 'chapter', 'attributes': {'chapter': chapter, 'readableAt': at.isoformat()},
         'relationships': [{'id': 'g', 'type': 'scanlation_group'},
                           {'id': dex_id(manga), 'type': 'manga', 'attributes': {'title': title, 'altTitles': alts}}]}
        for n, manga, title, alts, chapter, at in entries]}).encode()


def snapshot(title='Tracked One', aliases='', tracked=1, url='https://example.com/x'):
    return {'tables': {'manga': [{'id': 1, 'title': title, 'aliases': aliases, 'tracked': tracked}],
                       'sources': [{'id': 1, 'manga_id': 1, 'url': url}]}}


class World:
    """In-memory private repo, feeds and Discord."""
    def __init__(self):
        self.stored, self.version, self.posts, self.fail_post = None, 0, [], None
        self.feeds = {'thunder': [rss()], 'qi': rss()}
        self.mgeko = [mgeko_updates(('Ancient', 'ancient', 1, '2y ago'))]
        self.added = mgeko_added(('Ancient', 'ancient', 'Ch. 9 &nbsp;&#183;&nbsp; 2 years ago'))
        self.asura = asura_page(('Ancient', 'ancient', '6e0e08db', 9, datetime(2020, 1, 1, tzinfo=UTC), {}))
        self.dex = [mangadex((1, 1, {'en': 'Ancient'}, [], '9', datetime(2020, 1, 1, tzinfo=UTC)))]
        self.dex_covers = {}
        self.fetched, self.broken_pages, self.broken_status = [], (), 404

    def request(self, url, method='GET', body=None, token=None, tries=3):
        if url.startswith('https://api.github.com/'):
            assert '/contents/daily-digest.json' in url and token == 't'
            if method == 'GET':
                if self.stored is None:
                    return 404, b'{}'
                return 200, json.dumps({'encoding': 'base64', 'sha': str(self.version), 'content': base64.b64encode(self.stored).decode()}).encode()
            payload = json.loads(body)
            if payload.get('sha') != (str(self.version) if self.stored is not None else None):
                return 409, b'{}'
            self.stored, self.version = base64.b64decode(payload['content']), self.version + 1
            return 200, json.dumps({'content': {'sha': str(self.version)}}).encode()
        if url.startswith('https://discord.com/'):
            if self.fail_post == len(self.posts) + 1:
                return 403, b'{}'
            self.posts.append(json.loads(body))
            return 200, b'{"id":"1"}'
        self.fetched.append(url)
        if url.startswith(dd.MANGADEX_CHAPTERS):
            page = int(re.search(r'offset=(\d+)', url)[1]) // dd.MANGADEX_PAGE
            return (503, b'') if self.dex is None else (200, self.dex[page] if page < len(self.dex) else mangadex())
        if url.startswith(dd.MANGADEX_SERIES + '?'):
            if self.dex_covers is None:
                return 503, b''
            ids = [value for name, value in parse_qsl(url.split('?', 1)[1]) if name == 'ids[]']
            return 200, json.dumps({'data': [{'id': i, 'relationships': [{'type': 'cover_art', 'attributes': {'fileName': self.dex_covers[i]}}]} for i in ids if i in self.dex_covers]}).encode()
        if url == dd.ASURA_LIST:
            return (403, b'') if self.asura is None else (200, self.asura)
        if url == dd.MGEKO_ADDED:
            return (403, b'') if self.added is None else (200, self.added)
        if url.startswith(dd.MGEKO_UPDATES):
            page = int((re.search(r'page=(\d+)', url) or [0, 1])[1])
            return (403, b'') if self.mgeko is None else (200, self.mgeko[min(page, len(self.mgeko)) - 1])
        if 'qimanga.com' in url:
            return (500, b'') if self.feeds['qi'] is None else (200, self.feeds['qi'])
        page = int((re.search(r'paged=(\d+)', url) or [0, 1])[1])
        if page in self.broken_pages:
            return self.broken_status, b''
        ancient = rss(thunder('Ancient', 'ancient', 1, datetime(2020, 1, 1, tzinfo=UTC)))
        return 200, self.feeds['thunder'][page - 1] if page <= len(self.feeds['thunder']) else ancient

    def run(self, now, data=None):
        return dd.run(ENV, WEBHOOK, data or snapshot(), cloud_worker.store_url, self.request, now=now, pause=lambda _: None)

    @property
    def state(self):
        return json.loads(self.stored)

    def text(self):
        return '\n'.join(post['embeds'][0]['description'] for post in self.posts)


class DailyDigestTests(unittest.TestCase):
    def test_cutoff_is_2100_bangkok(self):
        self.assertEqual(dd.last_cutoff(datetime(2026, 12, 26, 13, 59, tzinfo=UTC)), datetime(2026, 12, 25, 14, tzinfo=UTC))
        self.assertEqual(dd.last_cutoff(datetime(2026, 12, 26, 14, 0, tzinfo=UTC)), datetime(2026, 12, 26, 14, tzinfo=UTC))

    def test_all_titles_sent_once_after_cutoff_with_star(self):
        world = World()
        at = BEFORE - timedelta(hours=1)
        world.feeds['thunder'] = [rss(thunder('Other', 'other', 5, at), thunder('Tracked One', 'tracked-one', 7, at - timedelta(hours=1)))]
        world.feeds['qi'] = rss(qi('Qi Title', 'qi-title', 3, at, premium=True))
        self.assertEqual(world.run(BEFORE)['messages'], 0)
        self.assertEqual(world.posts, [])
        world.run(AFTER)
        self.assertEqual(len(world.posts), 1)
        text = world.text()
        self.assertIn('26 ธ.ค. 2026', world.posts[0]['embeds'][0]['title'])
        self.assertLess(text.index('⭐ **Tracked One**'), text.index('• Other'))
        self.assertIn('[ตอน 7](https://en-thunderscans.com/tracked-one-chapter-7)', text)
        self.assertIn('• Qi Title — [ตอน 🔒 3]', text)
        self.assertEqual(world.posts[0]['allowed_mentions'], {'parse': []})
        world.run(AFTER + timedelta(hours=1))
        self.assertEqual(len(world.posts), 1)
        self.assertNotIn('DAILY_token', world.stored.decode())

    def test_items_after_cutoff_wait_for_next_day(self):
        world = World()
        world.feeds['thunder'] = [rss(thunder('Late', 'late', 1, AFTER - timedelta(minutes=5)), thunder('Early', 'early', 1, BEFORE))]
        world.run(BEFORE)
        world.run(AFTER)
        self.assertIn('Early', world.text())
        self.assertNotIn('Late', world.text())
        world.run(AFTER + timedelta(days=1))
        self.assertEqual(len(world.posts), 2)
        self.assertIn('Late', world.posts[1]['embeds'][0]['description'])
        self.assertNotIn('Early', world.posts[1]['embeds'][0]['description'])

    def test_entries_last_48_hours_but_unsent_ones_wait_for_the_digest(self):
        world = World()
        world.feeds['thunder'] = [rss(thunder('Sent', 'sent', 1, BEFORE))]
        world.run(BEFORE)
        world.run(AFTER)
        world.feeds['thunder'] = [rss()]
        world.run(BEFORE + timedelta(hours=47))
        self.assertEqual([i['title'] for i in world.state['items'].values()], ['Sent'])
        world.run(BEFORE + timedelta(hours=49))
        self.assertEqual(world.state['items'], {})
        waiting = World()
        waiting.feeds['thunder'] = [rss(thunder('Waiting', 'waiting', 1, BEFORE))]
        waiting.run(BEFORE)
        waiting.fail_post = 1
        with self.assertRaises(RuntimeError):
            waiting.run(AFTER)
        with self.assertRaises(RuntimeError):
            waiting.run(BEFORE + timedelta(hours=60))
        self.assertEqual([i['title'] for i in waiting.state['items'].values()], ['Waiting'])

    def test_first_run_ignores_older_history_and_empty_day_is_silent(self):
        world = World()
        world.feeds['thunder'] = [rss(thunder('Old', 'old', 1, BEFORE - timedelta(days=3)))]
        world.run(BEFORE)
        self.assertEqual(world.state['items'], {})
        world.run(AFTER)
        self.assertEqual(world.posts, [])
        self.assertEqual(world.state['sent_until'], dd.last_cutoff(AFTER).isoformat())

    def test_paginates_back_to_watermark_even_over_empty_page(self):
        world = World()
        world.feeds['thunder'] = [rss(thunder('A', 'a', 9, BEFORE)), rss(), rss(thunder('B', 'b', 2, BEFORE - timedelta(hours=5))),
                                  rss(thunder('C', 'c', 1, BEFORE - timedelta(days=2))), rss()]
        world.run(BEFORE)
        self.assertEqual({item['title'] for item in world.state['items'].values()}, {'A', 'B'})
        self.assertNotIn('https://en-thunderscans.com/feed/?paged=5', world.fetched)
        world.fetched.clear()
        world.run(BEFORE + timedelta(minutes=30))
        self.assertIn('https://en-thunderscans.com/feed/?paged=3', world.fetched)
        self.assertNotIn('https://en-thunderscans.com/feed/?paged=4', world.fetched)

    def test_temporary_error_on_later_page_is_retried(self):
        world = World()
        world.feeds['thunder'] = [rss(thunder('A', 'a', 1, BEFORE)), rss(thunder('B', 'b', 1, BEFORE - timedelta(hours=9)))]
        world.broken_pages, world.broken_status = (2,), 500
        self.assertIn('thunder', world.run(BEFORE)['errors'])
        self.assertEqual({item['title'] for item in world.state['items'].values()}, {'A'})
        self.assertNotIn('thunder', world.state['watermarks'])
        world.broken_pages = ()
        world.run(BEFORE + timedelta(minutes=30))
        self.assertEqual({item['title'] for item in world.state['items'].values()}, {'A', 'B'})

    def test_hidden_page_is_skipped_but_a_run_of_404_is_an_error(self):
        world = World()
        world.feeds['thunder'] = [rss(thunder('A', 'a', 1, BEFORE)), rss(), rss(thunder('B', 'b', 1, BEFORE - timedelta(hours=9)))]
        world.broken_pages = (2,)
        self.assertNotIn('errors', world.run(BEFORE))
        self.assertEqual({item['title'] for item in world.state['items'].values()}, {'A', 'B'})
        world = World()
        world.feeds['thunder'] = [rss(thunder('A', 'a', 1, BEFORE))]
        world.broken_pages = (2, 3, 4)
        self.assertIn('thunder', world.run(BEFORE)['errors'])
        self.assertNotIn('https://en-thunderscans.com/feed/?paged=5', world.fetched)

    def test_new_series_is_remembered_after_items_are_pruned(self):
        world = World()
        old = BEFORE - timedelta(days=5)
        world.feeds['qi'] = rss(qi('Fresh', 'fresh', 2, BEFORE), qi('Fresh', 'fresh', 1, BEFORE - timedelta(hours=1), premium=True),
                                qi('Prologue', 'prologue', 0, old), qi('Running', 'running', 10, BEFORE))
        world.run(BEFORE)
        self.assertEqual({item['title'] for item in world.state['new_series'].values()}, {'Fresh', 'Prologue'})
        self.assertNotIn('Prologue', {item['title'] for item in world.state['items'].values()})
        world.run(AFTER)
        # The same opening chapter becoming free later must not look like another launch.
        world.feeds['qi'] = rss(qi('Fresh', 'fresh', 1, AFTER + timedelta(days=10)))
        world.run(AFTER + timedelta(days=10))
        fresh = next(item for item in world.state['new_series'].values() if item['title'] == 'Fresh')
        self.assertEqual(datetime.fromisoformat(fresh['at']), BEFORE - timedelta(hours=1))
        world.feeds['qi'] = rss()
        world.run(AFTER + timedelta(days=130))
        self.assertEqual(world.state['new_series'], {})

    def test_mgeko_is_collected_for_the_web_but_never_sent_to_discord(self):
        world = World()
        world.mgeko = [mgeko_updates(("Hero's & Co", 'ab12-hero-s', '19-2', '12m ago'), ('Hour', 'hour', '30', '3h ago')),
                       mgeko_updates(('Old', 'old', '4', '1d ago'))]
        world.run(BEFORE)
        items = {item['title']: item for item in world.state['items'].values()}
        self.assertEqual(set(items), {"Hero's & Co", 'Hour'})
        hero = items["Hero's & Co"]
        self.assertEqual((hero['chapter'], hero['slug'], hero['url']),
                         ('19.2', 'ab12-hero-s', 'https://www.mgeko.cc/reader/en/ab12-hero-s-chapter-19-2-eng-li/'))
        self.assertEqual(datetime.fromisoformat(hero['at']), BEFORE - timedelta(minutes=12))
        # A later, coarser age must not move an entry already stored.
        world.mgeko = [mgeko_updates(("Hero's & Co", 'ab12-hero-s', '19-2', '1h ago'), ('Old', 'old', '4', '1d ago'))]
        world.run(AFTER)
        self.assertEqual(len([i for i in world.state['items'].values() if i['title'] == "Hero's & Co"]), 1)
        self.assertEqual(world.posts, [])
        self.assertEqual(world.state['sent_until'], dd.last_cutoff(AFTER).isoformat())
        world.mgeko = [mgeko_updates(('Old', 'old', '4', '9d ago'))]
        world.run(AFTER + timedelta(days=4))
        self.assertEqual(world.state['items'], {})

    def test_mgeko_new_series_come_from_recently_added_with_any_chapter(self):
        world = World()
        world.mgeko = [mgeko_updates(('Reupload', 'reupload', '1', '1h ago'), ('Old', 'old', '4', '2d ago'))]
        world.added = mgeko_added(('Bulk', 'bulk', 'Ch. 16 &nbsp;&#183;&nbsp; 23 hours ago'), ('Empty', 'empty', 'Ongoing'))
        world.run(BEFORE)
        self.assertEqual([(i['title'], i['chapter'], i['url']) for i in world.state['new_series'].values()],
                         [('Bulk', '16', 'https://www.mgeko.cc/manga/bulk/')])
        world.added = mgeko_added(('Bulk', 'bulk', 'Ch. 17 &nbsp;&#183;&nbsp; 1 hour ago'))
        world.run(AFTER + timedelta(days=3))
        bulk = next(iter(world.state['new_series'].values()))
        self.assertEqual(datetime.fromisoformat(bulk['at']), BEFORE - timedelta(hours=23))

    def test_mgeko_failure_or_new_layout_is_reported_without_blocking_discord(self):
        for page in (None, b'<html>changed</html>'):
            world = World()
            world.feeds['thunder'] = [rss(thunder('A', 'a', 1, BEFORE))]
            world.feeds['qi'] = rss(qi('Past', 'past', 5, BEFORE - timedelta(days=9)))
            world.mgeko = None if page is None else [page]
            world.added = page
            errors = world.run(BEFORE)['errors']
            self.assertEqual(set(errors), {'mgeko', 'mgeko_added'})
            self.assertNotIn('mgeko', world.state['watermarks'])
            world.run(AFTER)
            self.assertIn('• A', world.text())
            self.assertNotIn('Mgeko', world.text())
            self.assertNotIn('⚠️', world.text())

    def test_mgeko_reading_stops_at_page_limit(self):
        world = World()
        world.mgeko = [mgeko_updates(('A', 'a', '1', '1h ago'))]
        world.run(BEFORE)
        self.assertEqual(len([u for u in world.fetched if u.startswith(dd.MGEKO_UPDATES)]), dd.MAX_MGEKO_PAGES)

    def test_mgeko_ages(self):
        for text, expected in (('45s ago', 45), ('12m ago', 720), ('1 hour, 5 minutes ago', 3900), ('2 months ago', 5184000), ('just now', 0)):
            self.assertEqual(dd._age(text).total_seconds(), expected)
        self.assertIsNone(dd._age('Ongoing'))

    def test_asura_early_access_unlocks_and_link_code_changes_without_duplicates(self):
        world = World()
        at = BEFORE - timedelta(hours=1)
        early = {'early_access_until': (at + timedelta(hours=6)).isoformat()}
        world.asura = asura_page(('Demon’s "Way"', 'demons-way', '6e0e08db', 1, at, early), ('Half', 'half', '6e0e08db', 10.5, at, {}),
                                 ('Paid', 'paid', '6e0e08db', 7, at, {'is_premium': True}), ('Old', 'old', '6e0e08db', 3, at - timedelta(days=3), {}),
                                 ('Evil', 'evil', '6e0e08db/../../x', 1, at, {}))
        world.run(BEFORE)
        items = {item['title']: item for item in world.state['items'].values()}
        self.assertEqual({t: (i['chapter'], i['premium']) for t, i in items.items()},
                         {'Demon’s "Way"': ('1', True), 'Half': ('10.5', False), 'Paid': ('7', True)})
        self.assertEqual(items['Half']['url'], 'https://asurascans.com/comics/half-6e0e08db/chapter/10.5')
        world.asura = asura_page(('Demon’s "Way"', 'demons-way', 'aaaa1111', 1, at, early))
        world.run(AFTER + timedelta(hours=6))
        for saved in ('items', 'new_series'):
            demon = [i for i in world.state[saved].values() if i['slug'] == 'demons-way']
            self.assertEqual([(i['premium'], i['url']) for i in demon], [(False, 'https://asurascans.com/comics/demons-way-aaaa1111/chapter/1')])
        self.assertEqual(world.posts, [])

    def test_asura_block_or_new_layout_is_reported_without_blocking_others(self):
        for page in (None, b'<html>Just a moment</html>', b'<astro-island component-url="/_astro/LatestUpdates.x.js" props="{bad">'):
            world = World()
            world.asura = page
            world.feeds['thunder'] = [rss(thunder('A', 'a', 1, BEFORE))]
            self.assertEqual(set(world.run(BEFORE)['errors']), {'asura'})
            self.assertEqual(world.fetched.count(dd.ASURA_LIST), 1)
            world.run(AFTER)
            self.assertIn('• A', world.text())
            self.assertNotIn('Asura', world.text())

    def test_only_the_asura_list_may_exceed_the_normal_size_limit(self):
        self.assertEqual(list(cloud_worker.LARGE_PAGES), ['https://asurascans.com/comics'])

    def test_mangadex_titles_pages_and_new_series_stay_off_discord(self):
        world = World()
        at = BEFORE - timedelta(hours=1)
        world.dex = [mangadex((1, 11, {'en': 'English'}, [], '1', at), (2, 12, {'ja-ro': 'Romaji'}, [{'ja': 'x'}, {'en': 'Alt English'}], '10.5', at),
                              (3, 13, {'ja-ro': 'Only Romaji'}, [], None, at), (4, 14, {'en': 'Future'}, [], '1', BEFORE + timedelta(hours=5))),
                     mangadex((5, 11, {'en': 'English'}, [], '2', at), (6, 15, {'en': 'Two Days'}, [], '1', BEFORE - timedelta(days=2)))]
        self.assertNotIn('errors', world.run(BEFORE))
        self.assertEqual(sorted((i['title'], i['chapter']) for i in world.state['items'].values()),
                         [('Alt English', '10.5'), ('English', '1'), ('English', '2'), ('Only Romaji', '')])
        item = next(i for i in world.state['items'].values() if i['chapter'] == '1')
        self.assertEqual((item['url'], item['slug']), ('https://mangadex.org/chapter/' + dex_id(1), dex_id(11)))
        self.assertEqual({i['title'] for i in world.state['new_series'].values()}, {'English', 'Two Days'})
        self.assertEqual(len([u for u in world.fetched if u.startswith(dd.MANGADEX_CHAPTERS)]), 2)
        world.dex = [mangadex((9, 9, {'en': 'Quiet'}, [], '5', BEFORE - timedelta(days=9)))]
        world.run(AFTER)
        self.assertEqual(world.posts, [])
        world.run(BEFORE + timedelta(days=2))
        self.assertEqual(world.state['items'], {})
        world.run(BEFORE + timedelta(days=32))
        self.assertEqual(world.state['new_series'], {})

    def test_covers_come_from_each_site_and_never_enter_entries_or_discord(self):
        world, at = World(), BEFORE - timedelta(hours=1)
        world.asura = asura_page(('Asura One', 'asura-one', '6e0e08db', 5, at, {'comic_cover': 'https://cdn.asurascans.com/covers/one.webp'}),
                                 ('Bad Host', 'bad-host', '6e0e08db', 5, at, {'comic_cover': 'https://evil.test/one.webp'}))
        world.mgeko = [mgeko_updates(('Mgeko One', 'mgeko-one', 3, '1h ago')).replace(b'aria-label="Mgeko One"></a>', b'><img loading="lazy" src="https://imgsrv5.com/a/one.jpg" alt=""></a>')]
        world.feeds['qi'] = rss(qi('Qi One', 'qi-one', 2, at)).replace(b'</item>', b'<enclosure url="https://media.qimanga.com/one.webp" type="image/jpeg" length="0" /></item>')
        world.dex = [mangadex((1, 11, {'en': 'Dex One'}, [], '4', at), (2, 12, {'en': 'No Cover'}, [], '4', at))]
        world.dex_covers = {dex_id(11): 'art.png'}
        self.assertNotIn('errors', world.run(BEFORE))
        self.assertEqual(world.state['covers'], {
            'asura:asuraone': 'https://cdn.asurascans.com/covers/one.webp', 'mgeko:mgekoone': 'https://imgsrv5.com/a/one.jpg',
            'qi:qione': 'https://media.qimanga.com/one.webp', 'mangadex:dexone': f'https://uploads.mangadex.org/covers/{dex_id(11)}/art.png.256.jpg'})
        self.assertFalse(any('cover' in item for table in ('items', 'new_series') for item in world.state[table].values()))
        world.fetched.clear()
        world.run(AFTER)
        asked = [url for url in world.fetched if url.startswith(dd.MANGADEX_SERIES + '?')]
        self.assertEqual([dex_id(11) in url for url in asked], [False])
        self.assertNotIn('cover', json.dumps(world.posts))

    def test_tracked_series_keep_covers_after_their_entries_expire(self):
        world, at = World(), BEFORE - timedelta(hours=1)
        world.asura = asura_page(*((title, title.lower(), '6e0e08db', 5, at, {'comic_cover': f'https://cdn.asurascans.com/{title}.webp'}) for title in ('Kept', 'Dropped')))
        world.dex_covers = {dex_id(77): 'art.jpg'}
        data = snapshot('Kept', url=f'https://mangadex.org/title/{dex_id(77)}/kept')
        world.run(BEFORE, data)
        world.asura = asura_page(('Quiet', 'quiet', '6e0e08db', 9, datetime(2020, 1, 1, tzinfo=UTC), {}))
        world.run(BEFORE + timedelta(days=5), data)
        self.assertEqual(set(world.state['covers']), {'asura:kept', 'mangadex:kept'})

    def test_missing_mangadex_covers_never_block_the_digest(self):
        world = World()
        world.dex = [mangadex((1, 11, {'en': 'Dex'}, [], '4', BEFORE - timedelta(hours=1)))]
        world.dex_covers = None
        world.feeds['thunder'] = [rss(thunder('A', 'a', 1, BEFORE))]
        self.assertEqual(set(world.run(BEFORE)['errors']), {'mangadex_covers'})
        world.run(AFTER)
        self.assertIn('• A', world.text())

    def test_mangadex_failure_is_reported_without_blocking_others(self):
        for pages in (None, [b'{"result":"error"}'], [mangadex()]):
            world = World()
            world.dex = pages
            world.feeds['thunder'] = [rss(thunder('A', 'a', 1, BEFORE))]
            self.assertEqual(set(world.run(BEFORE)['errors']), {'mangadex'})
            world.run(AFTER)
            self.assertIn('• A', world.text())

    def test_full_file_drops_oldest_mangadex_entries_only(self):
        world = World()
        world.feeds['thunder'] = [rss(thunder('Keep', 'keep', 1, BEFORE - timedelta(hours=9)))]
        world.dex = [mangadex(*[(n, n, {'en': f'Dex {n}'}, [], '5', BEFORE - timedelta(minutes=n)) for n in range(1, 41)])]
        with patch.object(dd, 'SOFT_BYTES', 6000):
            self.assertIn('size', world.run(BEFORE)['errors'])
        titles = {i['title'] for i in world.state['items'].values()}
        self.assertLessEqual(len(world.stored), 6000)
        self.assertTrue({'Keep', 'Dex 1'} <= titles)
        self.assertNotIn('Dex 40', titles)

    def test_state_saved_before_new_series_existed_is_upgraded(self):
        state = dd.new_state(BEFORE)
        item = dd.parse_feed(rss(qi('Fresh', 'fresh', 1, BEFORE)), 'qi', BEFORE)[0]
        state['items'][dd._key(item)] = item
        dd.collect(state, BEFORE, World().request, lambda _: None)
        self.assertEqual(len(state['new_series']), 1)

    def test_page_limit_is_reported_as_gap(self):
        world = World()
        world.feeds['thunder'] = [rss(thunder('A', 'a', n, BEFORE)) for n in range(1, dd.MAX_THUNDER_PAGES + 5)]
        world.run(BEFORE)
        world.run(AFTER)
        self.assertIn('⚠️', world.text())
        self.assertEqual(world.state['gaps'], [])

    def test_one_site_failing_does_not_block_other(self):
        world = World()
        world.feeds['thunder'] = [rss(thunder('A', 'a', 1, BEFORE))]
        world.feeds['qi'] = None
        self.assertIn('qi', world.run(BEFORE)['errors'])
        self.assertNotIn('qi', world.state['watermarks'])
        world.run(AFTER)
        self.assertIn('• A', world.text())
        self.assertIn('⚠️ อ่านฟีดได้ไม่ครบ รายการอาจขาด: QiManga', world.text())

    def test_long_digest_splits_and_resumes_after_failed_post(self):
        world = World()
        titles = [f'Series {n} ' + 'x' * 80 for n in range(60)]
        world.feeds['thunder'] = [rss(*[thunder(title, f's{n}', 1, BEFORE) for n, title in enumerate(titles)])]
        world.run(BEFORE)
        world.fail_post = 2
        with self.assertRaisesRegex(RuntimeError, 'HTTP 403'):
            world.run(AFTER)
        self.assertEqual(len(world.posts), 1)
        world.fail_post = None
        world.run(AFTER + timedelta(minutes=20))
        self.assertGreater(len(world.posts), 2)
        text = world.text()
        for title in titles:
            self.assertEqual(text.count(title), 1)
        for post in world.posts:
            self.assertLessEqual(len(post['embeds'][0]['description']), 4096)

    def test_star_by_alias_or_source_slug_only_when_tracked(self):
        item = dict(site='qi', title='Any’s Name', slug='some-slug', chapter='1', url='https://qimanga.com/series/some-slug/chapter-1',
                    premium=False, at=BEFORE.isoformat(), sent=False)
        def line(data):
            return dd.digest_lines([('k', item)], data)[0][1]
        self.assertIn('⭐', line(snapshot('X', "Foo|Any's Name")))
        self.assertIn('⭐', line(snapshot('X', url='https://qimanga.com/series/some-slug')))
        self.assertNotIn('⭐', line(snapshot('X', url='https://en-thunderscans.com/comics/some-slug/')))
        self.assertNotIn('⭐', line(snapshot("Any's Name", tracked=0)))

    def test_ranges_and_premium_then_free(self):
        self.assertEqual(dd.chapter_ranges(['488', '486', '487', '490', '109.1']), '109.1, 486–488, 490')
        free, paid = dd.parse_feed(rss(qi('T', 't', 4, BEFORE), qi('T', 't', 4, BEFORE, premium=True)), 'qi', BEFORE)
        self.assertNotEqual(dd._key(free), dd._key(paid))

    def test_parser_real_world_shapes_and_untrusted_links(self):
        items = dd.parse_feed(rss(
            ('Solo [Novel] Chapter 488', 'https://en-thunderscans.com/solo-novel-chapter-488/', BEFORE),
            ('Hell ~Mode~ Chapter 109.1', 'https://en-thunderscans.com/hell-chapter-109-1/', BEFORE),
            ('Site notice', 'https://en-thunderscans.com/notice/', BEFORE),
            ('Evil Chapter 1', 'https://evil.test/evil-chapter-1/', BEFORE),
            ('Evil Chapter 2', 'https://en-thunderscans.com/a)[x](b/', BEFORE)), 'thunder', BEFORE)
        self.assertEqual([(i['title'], i['chapter'], i['slug']) for i in items],
                         [('Solo [Novel]', '488', 'solo-novel'), ('Hell ~Mode~', '109.1', 'hell'), ('Site notice', '', 'notice')])
        self.assertIn(r'Solo \[Novel\]', dd.digest_lines([('k', items[0])], snapshot())[0][1])
        with self.assertRaises(ValueError):
            dd.parse_feed(b'<!DOCTYPE x><rss/>', 'qi', BEFORE)


class WorkerIntegrationTests(unittest.TestCase):
    def invoke(self, env, digest):
        with patch.dict(os.environ, env, clear=True), \
             patch.object(cloud_worker, 'read_store', return_value=(snapshot(), 'sha')), \
             patch.object(cloud_worker, 'process_snapshot', return_value={'checked': 1, 'new': 0}), \
             patch.object(cloud_worker, 'write_store') as write, \
             patch.object(cloud_worker, 'run_digest', digest), patch('builtins.print') as output:
            try:
                cloud_worker.main()
                code = 0
            except SystemExit as exc:
                code = exc.code
        return code, write.call_count, output.call_args.args[0]

    def test_disabled_without_secret(self):
        def never(*_):
            raise AssertionError('digest must not run')
        code, writes, text = self.invoke({}, never)
        self.assertEqual((code, writes), (0, 1))
        self.assertNotIn('daily_digest', text)

    def test_failure_is_visible_after_main_data_is_saved(self):
        def broken(*_):
            raise RuntimeError('boom')
        code, writes, text = self.invoke({'MW_DISCORD_DAILY_WEBHOOK_URL': WEBHOOK}, broken)
        self.assertEqual((code, writes), (1, 1))
        self.assertIn('boom', text)
        self.assertNotIn('DAILY_token', text)

    def test_daily_test_requires_valid_secret(self):
        with patch.dict(os.environ, {'MW_DISCORD_DAILY_TEST': 'true'}, clear=True):
            with self.assertRaisesRegex(ValueError, 'MW_DISCORD_DAILY_WEBHOOK_URL'):
                cloud_worker.main()


if __name__ == '__main__':
    unittest.main()
