"""Immutable installation choices; old receipts retain their enhanced content."""
import os
from pathlib import Path

import bonus_content
import character_content
import sewers_ramp
import campaign_network

ORIGINAL_REVISION = 'original-playable-characters-network-v3'
ORIGINAL = {
    'packfile.pck': (110841601, '8e62822bed0a3367fe0311d89dc74b4abdf6f0e5e3e74182b960656e0240c3ac'),
    'LvlSingl.pck': (207954159, '97501a9a49d434f657d924b49852e3ec1d5e6e023b8bb28dbcda749b816567de'),
    'audio.pck': (137741272, 'ffa551a20dbe3abf0eb6359011fe62a693f7f8b67822920f2bb9d31fe77c2d43'),
}


def selected(metadata):
    value = metadata.get('content_profile', 'enhanced')
    if value not in ('original', 'enhanced'):
        raise ValueError('Unknown installation content choice; repair the installation record.')
    return value


def choose(previous, requested=None):
    if previous:
        current = selected(previous)
        if requested is not None and requested != current:
            raise ValueError('Content choices apply to fresh installations only. Existing content and saves were kept.')
        return current
    return selected({'content_profile': requested or 'original'})


def revision(metadata):
    return ORIGINAL_REVISION if selected(metadata) == 'original' else character_content.CONTENT_REVISION


def files(metadata):
    return ORIGINAL if selected(metadata) == 'original' else character_content.INSTALLED


def prepare(assets, payload, cancel, progress, *, profile, previous_assets=None):
    if selected({'content_profile': profile}) == 'enhanced':
        return character_content.prepare(assets, payload, cancel, progress, previous_assets=previous_assets)
    assets = Path(assets)
    metadata = character_content.catalog(Path(payload))
    for name in ORIGINAL:
        character_content.checked_file(assets / name, metadata['originals'][name], cancel)
    progress('Preparing original playable characters, models and animations...')
    target = assets / 'packfile.pck.original.tmp'
    try:
        target.write_bytes(bonus_content.patch_pack((assets / 'packfile.pck').read_bytes()))
        size, digest = campaign_network.BASE_PACKS['original']
        character_content.checked_file(target, {'size': size, 'sha256': digest}, cancel)
        cancel()
        os.replace(target, assets / 'packfile.pck')
    finally:
        target.unlink(missing_ok=True)
    target = assets / 'LvlSingl.pck.original.tmp'
    try:
        sewers_ramp.prepare_archive(assets / 'LvlSingl.pck', target, cancel)
        size, digest = ORIGINAL['LvlSingl.pck']
        character_content.checked_file(target, {'size': size, 'sha256': digest}, cancel)
        cancel()
        os.replace(target, assets / 'LvlSingl.pck')
    finally:
        target.unlink(missing_ok=True)

    target = assets / 'packfile.pck.network.tmp'
    try:
        campaign_network.prepare_archive(assets / 'packfile.pck', target, 'original', cancel)
        size, digest = ORIGINAL['packfile.pck']
        character_content.checked_file(target, {'size': size, 'sha256': digest}, cancel)
        cancel()
        os.replace(target, assets / 'packfile.pck')
    finally:
        target.unlink(missing_ok=True)
