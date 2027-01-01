"""Read public GitLab and GitHub release metadata without modifying an installation."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from email.utils import parsedate_to_datetime
import time
from datetime import datetime, timezone
import json
import http.client
import os
import re
import urllib.error
import urllib.request

REPOSITORY = 'https://gitlab.com/linkssy4/darkwatch-darker-edition'
API = 'https://gitlab.com/api/v4/projects/90892739'
API_URL = API + '/releases?per_page=30'
GITHUB = 'https://github.com/linkssy2/DarkwatchDarkerEdition'
GH_API = 'https://api.github.com/repos/linkssy2/DarkwatchDarkerEdition/releases?per_page=30'
AGENT = 'Darkwatch-Darker-Edition/'
retry_after = {}
TIMEOUT = 5
MAX_BYTES = 2 * 1024 * 1024
MAX_DOWNLOAD = 2 * 1024 ** 3
SUFFIX = {'windows': 'Windows-x64.zip', 'linux': 'Linux-Proton-Experimental.tar.gz'}
APPIMAGE = 'Darkwatch-Linux-x64.AppImage'
RAW = re.compile(re.escape(REPOSITORY) + r'/-/raw/([0-9a-f]{40})/v([0-9]{1,4}\.[0-9]{1,4}(?:\.[0-9]{1,4})?)/'
                 r'([A-Za-z0-9][A-Za-z0-9.-]{0,127})(?:\?inline=false)?')


def managed():
    """RecompLauncher installs and updates this folder itself."""
    return os.environ.get('RECOMPLAUNCHER') == '1' or bool(os.environ.get('RECOMPLAUNCHER_DATA'))


def version(text):
    match = re.fullmatch(r'[vV]?([0-9]{1,4})\.([0-9]{1,4})(?:\.([0-9]{1,4}))?', text) if isinstance(text, str) else None
    return tuple(int(value or 0) for value in match.groups()) if match else None


def format_message(result, language='en'):
    spanish = language == 'es'
    source = result.get('source', 'GitLab')
    missing = result.get('unavailable_host')
    suffix = (f' {missing} no disponible.' if spanish else f' {missing} unavailable.') if missing else ''
    if result['status'] == 'available':
        latest = result['latest_version']
        return (f'Darkwatch {latest} está disponible en {source}.' if spanish else
                f'Darkwatch {latest} is available on {source}.') + suffix
    if result['status'] == 'current':
        return ('No hay una versión más reciente para esta plataforma.' if spanish else
                'No newer release is available for this platform.') + suffix
    if result['status'] == 'managed':
        return ('RecompLauncher mantiene este juego actualizado.' if spanish else
                'RecompLauncher keeps this game up to date.')
    return ('No se pudieron comprobar las actualizaciones. Puedes seguir jugando.' if spanish else
            'Check unavailable. Retry later or keep playing.')


def result(status, current, platform, **fields):
    value = dict(status=status, current_version=current, platform=platform, **fields)
    value['message'] = format_message(value)
    return value


def asset_name(latest, platform):
    if platform == 'appimage':
        return APPIMAGE
    return 'Darkwatch-Darker-Edition-' + latest + '-' + SUFFIX[platform]


def asset_location(url):
    """Accept only immutable project files with version-matched names."""
    match = RAW.fullmatch(url) if isinstance(url, str) else None
    if not match:
        raise ValueError('Invalid GitLab release URL.')
    commit, latest, name = match.groups()
    if (name != APPIMAGE and name != f'Darkwatch-Darker-Edition-{latest}-Russian-Translation.zip'
            and name not in (asset_name(latest, platform) for platform in SUFFIX)):
        raise ValueError('Invalid GitLab release filename.')
    return commit, latest, name


def published(release):
    if (not isinstance(release, dict) or release.get('upcoming_release') is not False or
            release.get('draft', False) is not False or release.get('prerelease', False) is not False):
        return False
    stamp = release.get('released_at')
    if not isinstance(stamp, str):
        return False
    try:
        when = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
        return when.tzinfo is not None and when <= datetime.now(timezone.utc)
    except (ValueError, OverflowError):
        return False


def select_release(releases, current_version, platform):
    current = version(current_version)
    if current is None or platform not in (*SUFFIX, 'appimage') or not isinstance(releases, list):
        return result('unavailable', current_version, platform)
    choices = []
    for release in releases:
        if not published(release):
            continue
        tag = release.get('tag_name')
        number = version(tag)
        if number is None or not tag.startswith('v'):
            continue
        page = REPOSITORY + '/-/releases/' + tag
        links = release.get('_links')
        if not isinstance(links, dict) or links.get('self') != page:
            continue
        latest = tag[1:]
        name = asset_name(latest, platform)
        assets = release.get('assets')
        if not isinstance(assets, dict) or not isinstance(assets.get('links'), list):
            continue
        matches = [item for item in assets['links'] if isinstance(item, dict) and item.get('name') == name]
        if len(matches) != 1:
            continue
        url = matches[0].get('url')
        try:
            if asset_location(url)[1:] != (latest, name):
                continue
        except ValueError:
            continue
        choices.append((number, latest, page, url))
    if not choices:
        return result('unavailable', current_version, platform)
    number, latest, page, url = max(choices, key=lambda item: item[0])
    if any(item[1] == latest and item[3] != url for item in choices):
        return result('unavailable', current_version, platform)
    if number > current:
        return result('available', current_version, platform, latest_version=latest, release_url=page,
                      asset_name=asset_name(latest, platform), asset_url=url)
    return result('current', current_version, platform, latest_version=latest)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, new_url):
        return None


class GitHubRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, new_url):
        if request.full_url.startswith(GITHUB + '/releases/download/') and cdn(new_url):
            return super().redirect_request(request, fp, code, message, headers, new_url)
        return None


def cdn(url):
    return url.startswith('https://release-assets.githubusercontent.com/') and '#' not in url


def github_asset(url):
    match = re.fullmatch(re.escape(GITHUB) + r'/releases/download/v([0-9.]+)/([A-Za-z0-9.-]+)', url)
    if not match or not version(match[1]) or not any(
            asset_name(match[1], platform) == match[2] for platform in (*SUFFIX, 'appimage')):
        raise ValueError('Invalid GitHub release URL.')
    return match.groups()


def github(releases, current_version, platform):
    if not isinstance(releases, list):
        raise ValueError('Invalid GitHub response.')
    choices = []
    for release in releases:
        if (not isinstance(release, dict) or release.get('draft') is not False or
                release.get('prerelease') is not False or release.get('upcoming_release', False) is not False or
                not published(dict(upcoming_release=False, released_at=release.get('published_at')))):
            continue
        tag = release.get('tag_name')
        number = version(tag)
        if number is None or not tag.startswith('v'):
            continue
        page = GITHUB + '/releases/tag/' + tag
        assets = release.get('assets')
        if release.get('html_url') != page or not isinstance(assets, list):
            continue
        latest = tag[1:]
        name = asset_name(latest, platform)
        matches = [a for a in assets if isinstance(a, dict) and a.get('name') == name]
        if len(matches) != 1:
            continue
        item = matches[0]
        url = GITHUB + '/releases/download/' + tag + '/' + name
        size, digest = item.get('size'), item.get('digest')
        if (item.get('state') != 'uploaded' or item.get('browser_download_url') != url or
                type(size) is not int or not 0 < size <= MAX_DOWNLOAD or
                not isinstance(digest, str) or not re.fullmatch('sha256:[a-f0-9]{64}', digest)):
            continue
        choices.append((number, latest, page, name, url, size, digest))
    if not choices:
        return result('unavailable', current_version, platform)
    number, latest, page, name, url, size, digest = max(choices, key=lambda item: item[0])
    if number <= version(current_version):
        return result('current', current_version, platform, latest_version=latest)
    if any(item[3] == name and item[1] == latest and item[5:] != (size, digest) for item in choices):
        raise IntegrityError('Conflicting GitHub assets.')
    return result('available', current_version, platform, latest_version=latest, release_url=page,
                  asset_name=name, asset_url=url, asset_size=size, asset_digest=digest, source='GitHub')


class IntegrityError(ValueError):
    pass


def defer(host, headers):
    value = (headers or {}).get('Retry-After')
    if not value:
        return
    try:
        until = time.time() + int(value) if value.isdecimal() else parsedate_to_datetime(value).timestamp()
        retry_after[host] = max(retry_after.get(host, 0), until)
    except (ValueError, TypeError, OverflowError, OSError):
        pass


def query(host, current_version, platform):
    if retry_after.get(host, 0) > time.time():
        return None
    agent = AGENT + current_version
    opener = urllib.request.build_opener(NoRedirect())
    try:
        request = urllib.request.Request(GH_API if host == 'GitHub' else API_URL,
                                         headers={'Accept': 'application/json', 'User-Agent': agent})
        with opener.open(request, timeout=TIMEOUT) as response:
            data = response.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError('Release response exceeds the size limit')
        releases = json.loads(data.decode('utf-8'))
        info = (github if host == 'GitHub' else select_release)(releases, current_version, platform)
        if info['status'] == 'unavailable':
            return None
        info['source'] = host
        if info['status'] == 'available' and host == 'GitLab':
            commit, latest, name = asset_location(info['asset_url'])
            url = f'{API}/repository/files/v{latest}%2F{name}/raw?ref={commit}&lfs=false'
            pointer = urllib.request.Request(url, headers={'User-Agent': agent})
            with opener.open(pointer, timeout=TIMEOUT) as response:
                metadata = response.read(1025)
            match = re.fullmatch(rb'version https://git-lfs\.github\.com/spec/v1\noid sha256:([0-9a-f]{64})\nsize ([1-9][0-9]{0,9})\n', metadata)
            if not match or int(match[2]) > MAX_DOWNLOAD:
                raise IntegrityError('Missing or invalid Git LFS file identity.')
            info.update(asset_digest='sha256:' + match[1].decode('ascii'), asset_size=int(match[2]))
        return info
    except IntegrityError:
        raise
    except urllib.error.HTTPError as error:
        defer(host, error.headers)
    except (OSError, ValueError, http.client.HTTPException, RecursionError):
        pass


def page_available(info):
    request = urllib.request.Request(info['release_url'], method='HEAD', headers={'User-Agent': AGENT})
    try:
        with urllib.request.build_opener(NoRedirect()).open(request, timeout=TIMEOUT) as response:
            return response.status == 200 and response.geturl() == info['release_url']
    except urllib.error.HTTPError as error:
        defer(info['source'], error.headers)
    except (OSError, http.client.HTTPException):
        pass
    return False


def check(current_version, platform='windows'):
    if managed():
        return result('managed', current_version, platform)
    unavailable = result('unavailable', current_version, platform)
    if version(current_version) is None or platform not in (*SUFFIX, 'appimage'):
        return unavailable
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(query, host, current_version, platform) for host in ('GitLab', 'GitHub')]
        try:
            offers = [item for task in as_completed(futures) if (item := task.result())]
        except IntegrityError:
            unavailable['message'] = 'Conflicting or invalid release identity. Retry later.'
            return unavailable
    if not offers:
        return unavailable
    offers.sort(key=lambda item: version(item['latest_version']), reverse=True)
    best = offers[0]
    if len(offers) == 2 and best['status'] == 'available' and best['latest_version'] == offers[1]['latest_version']:
        if any(best[k] != offers[1][k] for k in ('asset_size', 'asset_digest', 'asset_name')):
            unavailable['message'] = 'Conflicting release checksums or sizes. Retry later.'
            return unavailable
        best['mirror_url'] = offers[1]['asset_url']
    if platform == 'appimage' and best['status'] == 'available' and not page_available(best):
        if not best.get('mirror_url') or not page_available(offers[1]):
            return unavailable
        best = offers[1]
        offers = [best]
    if len(offers) == 1:
        best['unavailable_host'] = 'GitHub' if best['source'] == 'GitLab' else 'GitLab'
    best['message'] = format_message(best)
    return best
