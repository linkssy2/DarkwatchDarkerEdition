"""Release discovery is platform-specific, bounded, read-only and fails honestly."""
import copy
import http.client
import io
import json
from pathlib import Path
import sys
import unittest
import urllib.error
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'launcher'))
import release_check

REPO = 'https://gitlab.com/linkssy4/darkwatch-darker-edition'
PROJECT_API = 'https://gitlab.com/api/v4/projects/90892739'
API = PROJECT_API + '/releases?per_page=30'
COMMIT = 'acbd0123' * 5
SUFFIX = {'windows': 'Windows-x64.zip', 'linux': 'Linux-Proton-Experimental.tar.gz'}


def release(tag, platforms=('windows', 'linux'), **fields):
    assets = []
    for platform in platforms:
        name = ('Darkwatch-Linux-x64.AppImage' if platform == 'appimage' else
                'Darkwatch-Darker-Edition-' + tag.lstrip('vV') + '-' + SUFFIX[platform])
        assets.append(dict(name=name, url=f'{REPO}/-/raw/{COMMIT}/{tag}/{name}?inline=false'))
    return dict(tag_name=tag, upcoming_release=False, released_at='2025-06-18T10:23:40.561Z',
                _links={'self': f'{REPO}/-/releases/{tag}'}, assets={'links': assets}) | fields


def pointer(size=123, digest='a' * 64):
    return f'version https://git-lfs.github.com/spec/v1\noid sha256:{digest}\nsize {size}\n'.encode()


class Response(io.BytesIO):
    def __init__(self, body):
        super().__init__(body)
        self.read_sizes = []

    def read(self, size=-1):
        self.read_sizes.append(size)
        return super().read(size)


class ReleaseAssertions(unittest.TestCase):
    def unavailable(self, result):
        self.assertEqual(result['status'], 'unavailable')
        self.assertNotIn('release_url', result)
        self.assertNotIn('asset_url', result)
        self.assertTrue(result['message'])


class ReleaseSelectionTests(ReleaseAssertions):
    def test_versions_are_numeric_and_have_two_or_three_ascii_components(self):
        for text, expected in (('0.6', (0, 6, 0)), ('v0.6.1', (0, 6, 1)),
                               ('V1.20.3', (1, 20, 3)), ('0.10', (0, 10, 0))):
            with self.subTest(text=text):
                self.assertEqual(release_check.version(text), expected)
        for text in (None, 6, '', 'v', '6', '0.6.1.2', '0.6-beta', '0.6.1+build',
                     ' 0.6', '0.6\n', 'v0.-6', '０.６', '0.6/../../other'):
            with self.subTest(text=text):
                self.assertIsNone(release_check.version(text))

    def test_selects_numeric_newest_regardless_of_api_order(self):
        releases = [release('v0.9'), release('v0.10'), release('v0.6.1')]
        result = release_check.select_release(releases, '0.9', 'windows')
        self.assertEqual(result['status'], 'available')
        self.assertEqual(result['current_version'], '0.9')
        self.assertEqual(result['latest_version'], '0.10')
        self.assertEqual(result['release_url'], REPO + '/-/releases/v0.10')

    def test_asset_integrity_never_comes_from_link_metadata(self):
        candidate = release('v0.7', ('windows',))
        asset = candidate['assets']['links'][0]
        asset.update(digest='sha256:' + 'b' * 64, size=42)
        result = release_check.select_release([candidate, copy.deepcopy(candidate)], '0.6', 'windows')
        self.assertEqual(result['asset_name'], asset['name'])
        self.assertEqual(result['asset_url'], asset['url'])
        self.assertEqual(result['status'], 'available')
        self.assertNotIn('asset_size', result)
        self.assertNotIn('asset_digest', result)

    def test_equivalent_versions_and_ahead_builds_do_not_offer_downgrades(self):
        for current, tag in (('0.6', 'v0.6.0'), ('0.6.0', 'v0.6'), ('0.10', 'v0.9')):
            with self.subTest(current=current, tag=tag):
                result = release_check.select_release([release(tag)], current, 'windows')
                self.assertEqual(result['status'], 'current')
                self.assertNotIn('release_url', result)
                self.assertEqual(release_check.version(result['latest_version']), release_check.version(tag))

    def test_linux_only_release_is_not_offered_to_windows(self):
        releases = [release('v0.5.5', ('linux',)), release('v0.5')]
        windows = release_check.select_release(releases, '0.5', 'windows')
        linux = release_check.select_release(releases, '0.5', 'linux')
        self.assertEqual(windows['status'], 'current')
        self.assertEqual(windows['latest_version'], '0.5')
        self.assertEqual(linux['status'], 'available')
        self.assertEqual(linux['latest_version'], '0.5.5')

    def test_native_linux_and_proton_are_different_packages(self):
        releases = [release('v0.9.2', ('windows', 'appimage')), release('v0.9.0', ('linux',))]
        native = release_check.select_release(releases, '0.9.1', 'appimage')
        self.assertEqual(native['asset_name'], 'Darkwatch-Linux-x64.AppImage')
        self.assertEqual(native['latest_version'], '0.9.2')
        self.assertEqual(release_check.select_release(releases, '0.9.0', 'linux')['status'], 'current')

    def test_drafts_prereleases_and_unpublished_entries_are_not_releases(self):
        for fields in ({'draft': True}, {'prerelease': True}, {'draft': 0},
                       {'prerelease': None}, {'upcoming_release': True}, {'upcoming_release': 0},
                       {'released_at': None}, {'released_at': ''}, {'released_at': 'invalid'},
                       {'released_at': '2025-06-18T10:23:40'}, {'released_at': '2999-01-01T00:00:00Z'}):
            with self.subTest(fields=fields):
                result = release_check.select_release([release('v0.9', **fields), release('v0.6')], '0.5', 'windows')
                self.assertEqual(result['latest_version'], '0.6')

    def test_invalid_tags_and_unusable_response_shapes_are_unavailable(self):
        for payload in (None, {}, {'message': 'rate limit'}, '', [], [None, 1, []],
                        [release('v0.7-rc1')], [release('0.7/../../other')],
                        [release('0.7')], [release('V0.7')]):
            with self.subTest(payload=payload):
                self.unavailable(release_check.select_release(payload, '0.6', 'windows'))
        result = release_check.select_release([None, {}, release('v0.7')], '0.6', 'windows')
        self.assertEqual(result['status'], 'available')

    def test_asset_must_match_the_tag_and_platform_not_source_or_hd_only(self):
        duplicate = release('v0.7', ('windows',))['assets']['links'] * 2
        for assets in ([], None, {}, release('v0.6')['assets'], release('v0.7', ('linux',))['assets'],
                       {'links': None}, {'links': [None, {}]}, {'links': duplicate}, {'sources': [dict(format='zip')]},
                       {'links': [dict(name='Source-code.zip'), dict(name='Darkwatch-HD-Textures.zip.001')]}):
            with self.subTest(assets=assets):
                self.unavailable(release_check.select_release([release('v0.7', assets=assets)], '0.6', 'windows'))

    def test_download_link_must_pin_commit_and_exact_filename(self):
        for ref in ('main', 'release-assets', COMMIT[:-1], COMMIT.upper(), 'z' * 40):
            with self.subTest(ref=ref):
                candidate = release('v0.7', ('windows',))
                asset = candidate['assets']['links'][0]
                asset['url'] = asset['url'].replace(COMMIT, ref)
                self.unavailable(release_check.select_release([candidate], '0.6', 'windows'))
        candidate = release('v0.7', ('windows',))
        asset = candidate['assets']['links'][0]
        asset['url'] = asset['url'].replace('Windows-x64', 'Source')
        self.unavailable(release_check.select_release([candidate], '0.6', 'windows'))

    def test_release_and_download_urls_must_be_exact_trusted_locations(self):
        for location in ('self', 'url'):
            original = release('v0.7', ('windows',))
            url = original['_links']['self'] if location == 'self' else original['assets']['links'][0]['url']
            bad_urls = (None, url.replace('https:', 'http:'), url.replace('gitlab.com', 'gitlab.com.evil.test'),
                        url.replace('gitlab.com', 'gitlab.com@evil.test'),
                        url.replace('/linkssy4/', '/another-owner/'), url + '?redirect=evil',
                        url + '#other', url + '/', url.replace('/v0.7', '/v0.6'))
            for bad in bad_urls:
                with self.subTest(location=location, url=bad):
                    candidate = copy.deepcopy(original)
                    target = candidate['_links'] if location == 'self' else candidate['assets']['links'][0]
                    target[location] = bad
                    self.unavailable(release_check.select_release([candidate], '0.6', 'windows'))

    def test_invalid_current_version_or_platform_is_unavailable(self):
        for current, platform in (('unknown', 'windows'), (None, 'windows'),
                                  ('0.6', 'macos'), ('0.6', None)):
            with self.subTest(current=current, platform=platform):
                self.unavailable(release_check.select_release([release('v0.7')], current, platform))
                with patch.object(release_check.urllib.request, 'build_opener') as opener:
                    self.unavailable(release_check.check(current, platform))
                    opener.assert_not_called()

    def test_selection_preserves_input_metadata(self):
        releases = [release('v0.6'), release('v0.7', ('linux',))]
        before = copy.deepcopy(releases)
        release_check.select_release(releases, '0.5', 'windows')
        release_check.select_release(releases, '0.5', 'linux')
        self.assertEqual(releases, before)

    def test_messages_are_available_in_english_and_spanish(self):
        for payload, current in (([release('v0.7')], '0.6'), ([release('v0.6')], '0.6'), ([], '0.6')):
            result = release_check.select_release(payload, current, 'windows')
            english = release_check.format_message(result)
            spanish = release_check.format_message(result, 'es')
            self.assertEqual(result['message'], english)
            self.assertTrue(spanish)
            self.assertNotEqual(english, spanish)
            if result['status'] == 'available':
                self.assertIn('0.7', english)
                self.assertIn('0.7', spanish)
                self.assertIn('GitLab', english)
                self.assertIn('GitLab', spanish)


class ReleaseNetworkTests(ReleaseAssertions):
    def setUp(self):
        # These transport fixtures exercise only GitLab. Dual-host tests mock both feeds.
        query = release_check.query
        stub = patch.object(release_check, 'query', lambda host, *args: query(host, *args) if host == 'GitLab' else None)
        stub.start()
        self.addCleanup(stub.stop)

    def fetch(self, body, lfs=None):
        response = Response(body)
        opener = Mock()
        opener.open.side_effect = [response] if lfs is None else [response, lfs]
        with patch.object(release_check.urllib.request, 'build_opener', return_value=opener) as build:
            result = release_check.check('0.6', 'windows')
        return result, opener, response, build

    def test_requests_are_fixed_https_anonymous_timeout_bounded_and_no_redirects(self):
        lfs = Response(pointer())
        result, opener, response, build = self.fetch(json.dumps([release('v0.7')]).encode(), lfs)
        self.assertEqual(result['status'], 'available')
        self.assertEqual(result['asset_size'], 123)
        self.assertEqual(result['asset_digest'], 'sha256:' + 'a' * 64)
        file_api = PROJECT_API + '/repository/files/v0.7%2FDarkwatch-Darker-Edition-0.7-Windows-x64.zip/raw'
        self.assertEqual([call.args[0].full_url for call in opener.open.call_args_list],
                         [API, f'{file_api}?ref={COMMIT}&lfs=false'])
        for call in opener.open.call_args_list:
            request = call.args[0]
            self.assertEqual(request.get_method(), 'GET')
            self.assertEqual(call.kwargs['timeout'], 5)
            self.assertNotIn('authorization', {name.lower() for name, value in request.header_items()})
            self.assertIsNone(request.data)
        self.assertEqual(response.read_sizes, [2 * 1024 * 1024 + 1])
        self.assertEqual(lfs.read_sizes, [1025])
        handler = build.call_args.args[0]
        self.assertIsNone(handler.redirect_request(request, None, 302, 'Found', {}, 'https://other.test/'))

    def test_no_pointer_request_for_current_or_older_release(self):
        result, opener, _, _ = self.fetch(json.dumps([release('v0.6'), release('v0.5')]).encode())
        self.assertEqual(result['status'], 'current')
        opener.open.assert_called_once()

    def test_malformed_unbounded_or_partial_lfs_metadata_never_offers_download(self):
        feed = json.dumps([release('v0.7')]).encode()
        for body in (b'', b'not a pointer', b'\xff', pointer(0), pointer(-1), pointer(2 * 1024**3 + 1),
                     pointer('1.5'), pointer(digest='0' * 63), pointer(digest='x' * 64),
                     pointer().replace(b'sha256', b'sha512'), pointer().replace(b'v1', b'v2'),
                     pointer() + b'size 456\n', pointer() + b' ' * 1025):
            with self.subTest(body=body[:140]):
                lfs = Response(body)
                result, _, _, _ = self.fetch(feed, lfs)
                self.unavailable(result)
                self.assertEqual(lfs.read_sizes, [1025])

    def test_pointer_failure_can_be_retried_without_stale_download(self):
        feed = json.dumps([release('v0.7')]).encode()
        opener = Mock()
        opener.open.side_effect = [Response(feed), TimeoutError('offline'), Response(feed), Response(pointer())]
        with patch.object(release_check.urllib.request, 'build_opener', return_value=opener):
            self.unavailable(release_check.check('0.6', 'windows'))
            result = release_check.check('0.6', 'windows')
        self.assertEqual(result['status'], 'available')
        self.assertEqual(result['asset_digest'], 'sha256:' + 'a' * 64)

    def test_network_rate_limit_and_http_failures_are_unavailable_not_current(self):
        failures = [TimeoutError('timed out'), urllib.error.URLError('offline'),
                    http.client.IncompleteRead(b'['), http.client.BadStatusLine('invalid HTTP')]
        failures.extend(urllib.error.HTTPError(API, code, 'unavailable', {}, None) for code in (302, 403, 429, 500))
        for error in failures:
            with self.subTest(error=repr(error)):
                opener = Mock()
                opener.open.side_effect = error
                with patch.object(release_check.urllib.request, 'build_opener', return_value=opener):
                    self.unavailable(release_check.check('0.6', 'windows'))

    def test_malformed_or_oversized_body_fails_without_an_unbounded_read(self):
        for body in (b'not json', b'\xff', b'{"message":"API rate limit exceeded"}',
                     b'[]', b' ' * (2 * 1024 * 1024 + 2)):
            with self.subTest(length=len(body), prefix=body[:30]):
                result, opener, response, build = self.fetch(body)
                self.unavailable(result)
                self.assertEqual(response.read_sizes, [2 * 1024 * 1024 + 1])

    def test_recomplauncher_skips_the_network_check(self):
        with patch.dict(release_check.os.environ, {'RECOMPLAUNCHER': '1'}), \
                patch.object(release_check.urllib.request, 'build_opener') as build:
            result = release_check.check('0.6', 'windows')
        build.assert_not_called()
        self.assertEqual(result['status'], 'managed')
        self.assertIn('RecompLauncher', result['message'])

    def test_check_and_format_need_no_local_files_or_installation(self):
        response = Response(json.dumps([release('v0.7')]).encode())
        opener = Mock()
        opener.open.side_effect = [response, Response(pointer())]
        with patch.object(release_check.urllib.request, 'build_opener', return_value=opener), \
                patch('builtins.open', side_effect=AssertionError('Release check accessed a local file')), \
                patch('io.open', side_effect=AssertionError('Release check accessed a local file')):
            result = release_check.check('0.6', 'linux')
            self.assertEqual(result['status'], 'available')
            self.assertIn('0.7', release_check.format_message(result, 'es'))
        self.assertEqual(opener.open.call_count, 2)


if __name__ == '__main__':
    unittest.main()
