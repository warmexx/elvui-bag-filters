"""Generate <Flavor>/ItemClass.lua from the game's own item class tables.

The ItemClass and ItemSubClass DB2 tables of the latest build of each game
version are downloaded from wago.tools. Every class and subclass in them is
written to the flavor's ItemClass.lua, except:

  - entries whose name marks them as unused ("OBSOLETE", "RESERVED"), and the
    placeholder subclass -1 ("NewItem");
  - entries listed in EXCLUDE below (certainly unused, but not marked as such).

A class that is left with a single subclass gets no subclass list.
Battle pets are the exception: their subclass is the pet type.

Usage (from the repository root):

    python Tools/generate_itemclass.py           regenerate all flavors
    python Tools/generate_itemclass.py --usage   also report subclasses no item uses
                                                 (downloads the much larger Item table)

Review the changes with git diff before committing. In the game (enUS client),
/run ElvUI_BagFilter.Check() compares the loaded list with what the client knows.

To support another game version: add it to FLAVORS, add its folder to the TOC
with the matching [AllowLoadGameType ...] and add its interface number.
"""

import argparse
import collections
import csv
import io
import json
import os
import re
import sys
import urllib.request

WAGO = 'https://wago.tools'

# Folder in this repository -> wago.tools product. Keep in step with the TOC.
FLAVORS = [
    ('Mainline', 'wow'),               # Retail                  [AllowLoadGameType standard]
    ('Mists', 'wow_classic'),          # Mists of Pandaria       [AllowLoadGameType mists]
    ('BCC', 'wow_anniversary'),        # The Burning Crusade     [AllowLoadGameType tbc]
    ('Classic', 'wow_classic_era'),    # Classic Era             [AllowLoadGameType vanilla]
    ('Forever', 'wowf'),               # Forever                 [AllowLoadGameType camelot]
]

# Names Blizzard uses for classes and subclasses that are no longer in use.
UNUSED = re.compile(r'obsolete|reserved', re.IGNORECASE)

TWO_HANDED_EXOTICS = 'Two-Handed Exotics: never used'

# Classes and subclasses to leave out per folder although their name looks fine:
# (classID, subClassID): reason, with subClassID None for a whole class. Only for
# entries that are certainly dead: no item uses them (see --usage) and the game
# mechanic is gone or never existed in that version. A new subclass without items
# yet stays: its items may still come.
EXCLUDE = {
    'Mainline': {
        (2, 12): 'Cat Claws: never used',
        (3, 4): 'Spirit: stat removed in Legion',
        (4, 7): 'Libram: relic slot removed in Mists of Pandaria',
        (4, 8): 'Idol: relic slot removed in Mists of Pandaria',
        (4, 9): 'Totem: relic slot removed in Mists of Pandaria',
        (4, 10): 'Sigil: relic slot removed in Mists of Pandaria',
        (4, 11): 'Relic: relic slot removed in Mists of Pandaria',
        (11, 3): 'Ammo Pouch: ammunition removed in Cataclysm',
    },
    'Mists': {
        (2, 11): 'One-Handed Exotics: never used',
        (2, 12): TWO_HANDED_EXOTICS,
        (2, 17): 'Spears: not in Mists of Pandaria',
        (5, None): 'Reagent: reagents are Miscellaneous > Reagent in Mists of Pandaria',
    },
    'BCC': {
        (2, 12): TWO_HANDED_EXOTICS,
        (4, 5): 'Cosmetic: added in Legion',
        (7, 0): 'Trade Goods: no items use it',
    },
    'Classic': {
        (1, 4): 'Engineering Bag: added in The Burning Crusade',
        (2, 12): TWO_HANDED_EXOTICS,
        (4, 5): 'Cosmetic: added in Legion',
    },
    'Forever': {
        (2, 12): TWO_HANDED_EXOTICS,
    },
}

BATTLEPET = 17
PET_TYPES = ['Humanoid', 'Dragonkin', 'Flying', 'Undead', 'Critter',
             'Magic', 'Elemental', 'Beast', 'Aquatic', 'Mechanical']


def fetch(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'ElvUI_BagFilter item class generator'})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read().decode('utf-8')


def table(name, build):
    return list(csv.DictReader(io.StringIO(fetch(f'{WAGO}/db2/{name}/csv?build={build}'))))


def subclass_names(build):
    names = collections.defaultdict(dict)
    for r in table('ItemSubClass', build):
        name = r['DisplayName_lang']
        if r['VerboseName_lang'] and r['VerboseName_lang'] != name:
            name = f"{name} ({r['VerboseName_lang']})"
        names[int(r['ClassID'])][int(r['SubClassID'])] = name
    return names


def keep_subclasses(class_id, names, excluded):
    """The subclasses to list, [] for none, or None to leave the class out."""
    if class_id == BATTLEPET:
        return list(enumerate(PET_TYPES))
    if not names:
        return []  # a class without subclass rows, such as WoW Token in the classic clients
    subs = [(sub_id, sub_name) for sub_id, sub_name in sorted(names.items())
            if sub_id >= 0 and not UNUSED.search(sub_name) and (class_id, sub_id) not in excluded]
    if not subs:
        return None
    return subs if len(subs) > 1 else []


def collect(build, folder):
    classes = {int(r['ClassID']): r['ClassName_lang'] for r in table('ItemClass', build)}
    subclasses = subclass_names(build)
    excluded = EXCLUDE[folder]
    result = []
    for class_id in sorted(classes):
        name = classes[class_id]
        if UNUSED.search(name) or (class_id, None) in excluded:
            continue
        subs = keep_subclasses(class_id, subclasses[class_id], excluded)
        if subs is not None:
            result.append((class_id, name, subs))

    for class_id, sub_id in excluded:
        if class_id not in classes or (sub_id is not None and sub_id not in subclasses[class_id]):
            print(f'  Warning: EXCLUDE[{folder!r}] names ({class_id}, {sub_id}), which the client does not have.')
    return result


def write_excluded(folder, lines):
    lines += [
        '',
        '-- Left out on purpose (EXCLUDE in Tools/generate_itemclass.py); ElvUI_BagFilter.Check() skips these.',
        'U.ItemClassExcluded = {',
    ]
    for (class_id, sub_id), reason in sorted(EXCLUDE[folder].items(), key=lambda e: (e[0][0], -1 if e[0][1] is None else e[0][1])):
        key = str(class_id) if sub_id is None else f'{class_id}/{sub_id}'
        lines.append(f"    ['{key}'] = true, -- {reason}")
    lines.append('};')


def write(folder, product, build, data):
    lines = [
        '-- Generated by Tools/generate_itemclass.py: do not edit by hand.',
        f'-- Source: ItemClass and ItemSubClass of {product} {build} (wago.tools).',
        'local U = select(2, ...);',
        '',
        'U.ItemClass = {',
    ]
    for class_id, name, subs in data:
        if subs:
            lines.append(f'    {{ id = {class_id}, subClass = {{ -- {name}')
            for sub_id, sub_name in subs:
                lines.append(f'        {{ id = {sub_id} }}, -- {sub_name}')
            lines.append('    }},')
        else:
            lines.append(f'    {{ id = {class_id} }}, -- {name}')
    lines.append('};')
    write_excluded(folder, lines)

    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), folder, 'ItemClass.lua')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    return path


def report_usage(folder, build, data):
    counts = collections.Counter((int(r['ClassID']), int(r['SubclassID'])) for r in table('Item', build))
    used = collections.Counter()
    for (class_id, _), n in counts.items():
        used[class_id] += n

    unused = []
    for class_id, name, subs in data:
        if class_id == BATTLEPET:
            continue
        if not used[class_id]:
            unused.append(f"    ({class_id}, None): '{name}: ...',")
        unused.extend(f"    ({class_id}, {sub_id}): '{sub_name}: ...',"
                      for sub_id, sub_name in subs if not counts[(class_id, sub_id)])
    if unused:
        print(f'  Listed, but no item in the client data uses it (add to EXCLUDE[{folder!r}] with the reason if certainly dead):')
        print('\n'.join(unused))
    else:
        print('  Every listed class and subclass is used by at least one item.')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--usage', action='store_true', help='report listed subclasses that no item uses')
    args = parser.parse_args()

    builds = json.loads(fetch(f'{WAGO}/api/builds/latest'))
    for folder, product in FLAVORS:
        build = builds[product]['version']
        data = collect(build, folder)
        path = write(folder, product, build, data)
        print(f'{folder}: {product} {build} -> {os.path.relpath(path)} '
              f'({len(data)} classes, {sum(len(s) for _, _, s in data)} subclasses)')
        if args.usage:
            report_usage(folder, build, data)


if __name__ == '__main__':
    sys.exit(main())
