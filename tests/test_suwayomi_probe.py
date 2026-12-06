import io
import json
import unittest
from unittest.mock import Mock, patch

from suwayomi_probe import EXTENSION_QUERY, MANGA_QUERY, graphql, inspect_extension, main


PACKAGE = 'eu.kanade.tachiyomi.extension.en.example'
SOURCE_ID = '9223372036854775807'
EXTENSION = {
    'pkgName': PACKAGE, 'name': 'Example', 'versionName': '1.6.1',
    'isInstalled': True, 'isObsolete': False,
    'source': {'nodes': [{'id': SOURCE_ID, 'name': 'Example', 'lang': 'en', 'supportsLatest': True}]},
}
MANGA = {
    'id': 7, 'sourceId': SOURCE_ID,
    'chaptersLastFetchedAt': '1780000000000',
    'chapters': {'totalCount': 121},
}
LATEST = {'chapters': {'nodes': [{
        'id': 42, 'name': 'Chapter 2.5', 'chapterNumber': 2.5,
        'uploadDate': '1780000000000',
    }]}}


class ExtensionProbeTests(unittest.TestCase):
    def test_inventory_reads_extension_without_requesting_manga(self):
        query = Mock(return_value={'extension': EXTENSION})
        self.assertEqual(inspect_extension(query, PACKAGE), {'extension': EXTENSION})
        query.assert_called_once_with(EXTENSION_QUERY, {'package': PACKAGE})

    def test_reads_stored_chapters_and_preserves_large_source_id(self):
        query = Mock(side_effect=[{'extension': EXTENSION}, {'manga': MANGA, **LATEST}])
        result = inspect_extension(query, PACKAGE, 7)
        self.assertEqual(result['manga']['stored_chapter_count'], 121)
        self.assertEqual(result['manga']['sourceId'], SOURCE_ID)
        self.assertEqual(result['latest_cached_chapter']['chapterNumber'], 2.5)
        query.assert_called_with(MANGA_QUERY, {'id': 7})

    def test_rejects_manga_from_a_different_source(self):
        query = Mock(side_effect=[{'extension': EXTENSION}, {'manga': {**MANGA, 'sourceId': '1'}, **LATEST}])
        with self.assertRaisesRegex(ValueError, 'แหล่งอื่น'):
            inspect_extension(query, PACKAGE, 7)

    def test_does_not_look_up_manga_when_extension_is_not_installed(self):
        query = Mock(return_value={'extension': {**EXTENSION, 'isInstalled': False}})
        with self.assertRaisesRegex(ValueError, 'ต้องติดตั้ง'):
            inspect_extension(query, PACKAGE, 7)
        self.assertEqual(query.call_count, 1)

    @patch('suwayomi_probe.graphql', side_effect=[{'extension': EXTENSION}, {'manga': MANGA, **LATEST}])
    def test_workflow_output_omits_private_metadata(self, _graphql):
        env = {'MW_SUWAYOMI_PACKAGE': PACKAGE, 'MW_SUWAYOMI_MANGA_ID': '7'}
        with patch.dict('os.environ', env, clear=True), patch('sys.argv', ['probe', '--summary']):
            with patch('sys.stdout', new_callable=io.StringIO) as output:
                main()
        self.assertEqual(json.loads(output.getvalue()), {
            'installed': True, 'obsolete': False, 'source_count': 1, 'stored_chapter_count': 121,
        })

    def test_rejects_invalid_package_without_querying(self):
        query = Mock()
        with self.assertRaisesRegex(ValueError, 'package'):
            inspect_extension(query, 'example\nmalicious')
        query.assert_not_called()

    def test_chapter_query_is_read_only_and_bounded(self):
        self.assertNotIn('mutation ', MANGA_QUERY)
        self.assertIn('first: 1', MANGA_QUERY)
        self.assertIn('chapters { totalCount }', MANGA_QUERY)
        self.assertNotIn('url', MANGA_QUERY)

    def test_rejects_graphql_errors_without_echoing_server_message(self):
        with patch('suwayomi_probe.PinnedHTTPS') as connection, patch('cloud_worker.socket.getaddrinfo', return_value=[(None, None, None, None, ('8.8.8.8', 443))]):
            response = connection.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b'{"errors":[{"message":"private backend detail"}]}'
            with self.assertRaisesRegex(ValueError, 'GraphQL error') as error:
                graphql('https://suwayomi.example', 'user', 'pass', EXTENSION_QUERY, {})
            self.assertNotIn('private backend detail', str(error.exception))

    @patch('suwayomi_probe.time.sleep')
    @patch('suwayomi_probe.PinnedHTTPS')
    @patch('cloud_worker.socket.getaddrinfo', return_value=[(None, None, None, None, ('8.8.8.8', 443))])
    def test_rate_limit_retries_with_bounded_delay(self, _dns, connection, sleep):
        first = connection.return_value.getresponse.return_value
        first.status = 429
        first.getheader.return_value = '99'
        first.read.return_value = b''
        second = Mock(status=200)
        second.read.return_value = b'{"data":{"extension":null}}'
        connection.return_value.getresponse.side_effect = [first, second]
        self.assertEqual(graphql('https://suwayomi.example', 'user', 'pass', EXTENSION_QUERY, {}), {'extension': None})
        sleep.assert_called_once_with(10)

    def test_requires_origin_and_basic_auth_before_network(self):
        with patch('suwayomi_probe.PinnedHTTPS') as connection:
            with self.assertRaisesRegex(ValueError, 'MW_SUWAYOMI_ORIGIN'):
                graphql('', 'user', 'pass', EXTENSION_QUERY, {})
            with self.assertRaisesRegex(ValueError, 'Basic Auth'):
                graphql('https://suwayomi.example', '', 'pass', EXTENSION_QUERY, {})
            connection.assert_not_called()

    @patch('suwayomi_probe.PinnedHTTPS')
    @patch('cloud_worker.socket.getaddrinfo', return_value=[(None, None, None, None, ('8.8.8.8', 443))])
    def test_sends_graphql_to_verified_origin_and_rejects_redirect(self, _dns, connection):
        client = connection.return_value
        response = client.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"data":{"extension":null}}'
        origin = 'https://suwayomi.example'
        self.assertEqual(graphql(origin, 'user', 'pass', EXTENSION_QUERY, {'package': PACKAGE}), {'extension': None})
        connection.assert_called_once_with('suwayomi.example', '8.8.8.8')
        args, kwargs = client.request.call_args
        self.assertEqual(args, ('POST', '/api/graphql'))
        self.assertEqual(kwargs['headers']['Authorization'], 'Basic dXNlcjpwYXNz')
        self.assertEqual(json.loads(kwargs['body'])['variables'], {'package': PACKAGE})
        response.status = 302
        with self.assertRaisesRegex(ValueError, 'HTTP 302'):
            graphql(origin, 'user', 'pass', EXTENSION_QUERY, {'package': PACKAGE})
        self.assertEqual(client.close.call_count, 2)

    @patch('suwayomi_probe.PinnedHTTPS')
    @patch('cloud_worker.socket.getaddrinfo', return_value=[(None, None, None, None, ('127.0.0.1', 443))])
    def test_refuses_private_host_before_sending_credentials(self, _dns, connection):
        with self.assertRaisesRegex(ValueError, 'เครือข่ายส่วนตัว'):
            graphql('https://suwayomi.example', 'user', 'pass', EXTENSION_QUERY, {})
        connection.assert_not_called()


if __name__ == '__main__':
    unittest.main()
