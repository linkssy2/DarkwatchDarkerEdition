"""Enroll shared campaign NPCs and visible equipment; never change layouts or scripts."""
from copy import deepcopy
import hashlib
import mmap
from pathlib import Path

import character_archive as archive
import character_assets as bxml

REVISION = 'campaign-network-assets-v1'
NPCS = ('AgentCassidy', 'AgentTala', 'Bandito', 'Banshee', 'BossCassidy', 'BossTala', 'BowBrave', 'CassidyRyder', 'CinematicCivJericho', 'CinematicCoOpJericho', 'CinematicJericho', 'CoffinReaper', 'DWPistolAgentFemale', 'DWPistolAgentMale', 'DWRifleAgentMale', 'DarkRyder', 'Gunslinger', 'Kegger', 'Oozer', 'Reaper', 'Rifleman', 'ScourgeV1', 'ScourgeV2', 'ScourgeV3', 'SuperBanshee', 'SuperReaper', 'SuperViper', 'TomahawkBrave', 'Townie', 'Townie_Anasazi01', 'Townie_Anasazi02', 'Townie_Butcher', 'Townie_Cowboy02', 'Townie_Cowboy04', 'Townie_Drunk', 'Townie_Gentleman01', 'Townie_Gentleman04', 'Townie_Lady01', 'Townie_Lady03', 'Townie_Lady04', 'Townie_Madame', 'Townie_Miner02', 'Townie_scientist', 'TurretAgent', 'Turretslinger', 'UndeadAgent', 'UndeadRyder', 'VampTala', 'Viper')
BASE_PACKS = {
    'original': (110109318, '4eb33149939efc9509620887383de8d551f6bca74935dadd52b6e26ac064a21a'),
    'enhanced': (227357669, 'a7915d4e4943bed000037805bbe218489cb7d35c06b3d175b0c60021295a49d2'),
}


def transform(resources):
    trees = {name: bxml.decode(raw) for name, raw in resources.items()}
    before = deepcopy(trees)
    definitions = [n for n in bxml.walk(trees['xml/componenttemplates.bxml'])
                   if n['attributes'].get('name') == 'NetworkedActorComponent']
    if len(definitions) != 1:
        raise ValueError('Ambiguous native network component')
    network = deepcopy(definitions[0])
    if [p['attributes'].get('name') for p in network['children']] != ['m_isObserver', 'm_migration', 'm_faultTolerant']:
        raise ValueError('Changed native ownership parameters')
    for param in network['children']:
        if param['attributes'].get('type') != 'bool' or param['attributes'].get('value') != 'false':
            raise ValueError('Changed native ownership defaults')
        param['attributes'].pop('edit', None)
    actors, duplicates = {}, set()
    for path, tree in trees.items():
        if path.startswith('xml/actortemplates'):
            for node in tree['children']:
                name = node['attributes'].get('name')
                if name in actors:
                    duplicates.add(name)
                actors[name] = (path, node)
    equipment = set()
    for name in NPCS:
        if name not in actors or name in duplicates:
            raise ValueError('Missing campaign NPC: ' + name)
        _, actor = actors[name]
        parts = {c['attributes'].get('name') for c in actor['children']}
        if (actor['attributes'].get('category') != 'NPC' or
                'CharacterStateMachineComponent' not in parts or 'PlayerComponent' in parts or
                'NetworkedActorComponent' in parts):
            raise ValueError('Changed or already enrolled campaign NPC: ' + name)
        for child in bxml.walk(actor):
            if child['name'] == 'inventoryItem':
                equipment.add(child['attributes']['actor'])
    targets = set(NPCS)
    for name in equipment:
        if name not in actors or name in duplicates:
            raise ValueError('Missing authored equipment: ' + name)
        _, actor = actors[name]
        parts = {c['attributes'].get('name') for c in actor['children']}
        # Logic-only attack emitters and runes retain their original host behavior.
        if 'RenderComponent' in parts and 'NetworkedActorComponent' not in parts:
            targets.add(name)
    changed = set()
    for name in sorted(targets):
        path, actor = actors[name]
        actor['children'].insert(0, deepcopy(network))
        changed.add(path)
    replacements = {path: bxml.encode(trees[path]) for path in sorted(changed)}
    for name in sorted(targets):
        actors[name][1]['children'].pop(0)
    if trees != before:
        raise ValueError('Unrelated campaign template changes')
    return replacements, {'npcs': list(NPCS), 'equipment': sorted(targets - set(NPCS)),
                          'resources': sorted(changed), 'inverse_equal': True}


def prepare_archive(source, destination, profile, cancel=lambda: None):
    source, destination = Path(source), Path(destination)
    expected_size, expected_hash = BASE_PACKS[profile]
    with source.open('rb') as stream:
        if source.stat().st_size != expected_size or hashlib.file_digest(stream, 'sha256').hexdigest() != expected_hash:
            raise ValueError('Campaign networking source archive differs from the prepared profile')
    cancel()
    with source.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as raw:
        resources = {e['name']: bytes(raw[e['offset']:e['offset'] + e['size']])
                     for e in archive.read(raw)['entries']
                     if e['name'] == 'xml/componenttemplates.bxml' or
                     (e['name'].startswith('xml/actortemplates') and e['name'].endswith('.bxml'))}
    replacements, report = transform(resources)
    cancel()
    archive.compose_file(source, replacements, destination, cancel)
    return report
