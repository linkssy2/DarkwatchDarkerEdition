"""Offline release discovery and transfer tests for the standalone updater."""
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
import urllib.error
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'launcher'), str(ROOT / 'tools')]
from test_release_check import release, pointer
import release_check as check
import release_download as staging


class Reply(io.BytesIO):
    status = 200
    headers = {}

    def __init__(self, url, body):
        self.url = url
        super().__init__(body)

    def geturl(self):
        return self.url


def github(ver, data, platform='windows'):
    name = check.asset_name(ver, platform)
    return dict(tag_name='v' + ver, draft=False, prerelease=False, published_at='2025-06-18T10:23:40Z',
                html_url=check.GITHUB + '/releases/tag/v' + ver, assets=[dict(
                    name=name, state='uploaded', size=len(data), digest='sha256:' + hashlib.sha256(data).hexdigest(),
                    browser_download_url=check.GITHUB + '/releases/download/v' + ver + '/' + name)])


class DualHostTests(unittest.TestCase):
    def setUp(self):
        self.body = b'fixture bytes'
        self.gh = [github('0.7', self.body)]
        self.gl = [release('v0.7')]
        self.down = set()
        self.calls = []
        self.addCleanup(check.retry_after.clear)
        network = patch.object(check.urllib.request.OpenerDirector, 'open', side_effect=self.open)
        network.start()
        self.addCleanup(network.stop)

    def open(self, request, timeout):
        url = request.full_url
        self.calls.append(url)
        if url in self.down:
            raise TimeoutError()
        if url == check.GH_API:
            return Reply(url, json.dumps(self.gh).encode())
        if url == check.API_URL:
            return Reply(url, json.dumps(self.gl).encode())
        if '/repository/files/' in url:
            return Reply(url, pointer(len(self.body), hashlib.sha256(self.body).hexdigest()))
        return Reply(url, self.body)

    def test_independent_feeds_and_retry(self):
        for api, expected in [(check.API_URL, 'GitHub'), (check.GH_API, 'GitLab')]:
            self.down = {api}
            self.assertEqual(check.check('0.6')['source'], expected)
        self.down = {check.API_URL, check.GH_API}
        self.assertEqual(check.check('0.6')['status'], 'unavailable')
        self.down.clear()
        check.defer('GitHub', {'Retry-After': '20'})
        self.calls.clear()
        self.assertEqual(check.check('0.6')['source'], 'GitLab')
        self.assertNotIn(check.GH_API, self.calls)
        check.retry_after.clear()
        self.assertIn('mirror_url', check.check('0.6'))
        self.calls.clear()
        with patch.dict(check.os.environ, RECOMPLAUNCHER='1'):
            self.assertEqual(check.check('0.6')['status'], 'managed')
        self.assertFalse(self.calls)

    def test_numeric_choice_and_conflict(self):
        self.gh += [github('0.8', self.body), dict(github('0.9', self.body), prerelease=True)]
        for _ in range(2):
            self.assertEqual(check.check('0.6')['latest_version'], '0.8')
            self.gh.reverse()
        self.assertEqual(check.check('0.8')['status'], 'current')
        self.gl.append(release('v0.9'))
        self.assertEqual(check.check('0.6')['latest_version'], '0.9')
        self.gh = [github('0.9', b'untrusted')]
        self.assertEqual(check.check('0.6')['status'], 'unavailable')
        self.gh = [github('0.9', b'X' * len(self.body))]
        self.assertEqual(check.check('0.6')['status'], 'unavailable')

    def test_native_appimage_uses_reachable_release_page(self):
        self.gh = [github('0.7', self.body, 'appimage')]
        self.gl = [release('v0.7', ('appimage',))]
        pages = [self.gh[0]['html_url'], self.gl[0]['_links']['self']]
        for unavailable, other in (pages, pages[::-1]):
            self.down = {unavailable}
            info = check.check('0.6', 'appimage')
            self.assertEqual(info['release_url'], other)
            self.assertEqual(info['asset_name'], 'Darkwatch-Linux-x64.AppImage')
        self.down = set(pages)
        self.assertEqual(check.check('0.6', 'appimage')['status'], 'unavailable')
        self.calls.clear()
        with patch.dict(check.os.environ, RECOMPLAUNCHER_DATA='manager'):
            self.assertEqual(check.check('0.6', 'appimage')['status'], 'managed')
        self.assertEqual(self.calls, [])

    def test_mirror_restarts_once_after_truncation_only(self):
        info = check.check('0.6')
        for _ in range(2):
            first, second = info['asset_url'], info['mirror_url']
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / 'payload.zip'
                for early, success in [(b'short', True), (b'X' * len(self.body), False)]:
                    with patch.object(check.urllib.request.OpenerDirector, 'open', side_effect=[
                            Reply(first, early), Reply(second, self.body)]) as requests:
                        args = (info, path, lambda *a, **kw: None, lambda: None)
                        if success:
                            staging.download(*args)
                            self.assertEqual(path.read_bytes(), self.body)
                            self.assertEqual(requests.call_count, 2)
                            self.assertEqual(requests.call_args.args[0].full_url, second)
                            path.unlink()
                        else:
                            with self.assertRaises(ValueError):
                                staging.download(*args)
                            self.assertEqual(requests.call_count, 1)
            info.update(asset_url=second, mirror_url=first)
        del info['mirror_url']
        with tempfile.TemporaryDirectory() as folder, patch.object(check.urllib.request.OpenerDirector, 'open',
                return_value=Reply(info['asset_url'], b'short')) as requests:
            path = Path(folder) / 'payload.zip'
            with self.assertRaises(ValueError):
                staging.download(info, path, lambda *a, **kw: None, lambda: None)
            self.assertFalse(path.exists())
            self.assertEqual(requests.call_count, 1)
