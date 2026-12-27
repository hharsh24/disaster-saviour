"""Tests the AI on the 300 photos in test_dataset.zip.

Run it from the project folder:   python -m ml.evaluate
It takes a few minutes. Run it again after you change a model or a scoring rule.

The photos are sorted into folders (Flood, Fire, Earthquake, Normal). There are no
people counts in this set, so it cannot tell us how well the app counts people.
"""
import zipfile
from collections import Counter
from pathlib import Path

from ml.inference import load_models, look_at_photo
from ml.photo import open_photo
from ml.scoring import DAMAGE_LEVEL, level, score, worst_damage

DATASET = Path(__file__).resolve().parent.parent / 'test_dataset.zip'
LEVELS = ('critical', 'high', 'medium', 'low')


def check_all():
    """Check every photo. Returns one row per photo."""
    load_models()
    rows = []
    with zipfile.ZipFile(DATASET) as archive:
        for path in sorted(name for name in archive.namelist() if name.endswith('.jpg')):
            image, _ = open_photo(archive.read(path))
            found = look_at_photo(image)
            names = [thing['name'] for thing in found['damage']]
            damage = worst_damage(DAMAGE_LEVEL.get(name) for name in names)
            rows.append({
                'photo': path,
                'type': path.split('/')[-2],
                'people': len(found['people']),
                'names': names,
                'level': level(score(len(found['people']), damage)),
            })
    return rows


def show(rows):
    print(f"\n{'Photos of':<12}{'Total':>6}" + ''.join(f'{name.title():>10}' for name in LEVELS))
    for kind in sorted({row['type'] for row in rows}):
        group = [row for row in rows if row['type'] == kind]
        count = Counter(row['level'] for row in group)
        print(f'{kind:<12}{len(group):>6}' + ''.join(f'{count[name]:>10}' for name in LEVELS))

    normal = [row for row in rows if row['type'] == 'Normal']
    disasters = [row for row in rows if row['type'] != 'Normal']
    print(f"\nDisaster photos marked Low (missed):       {sum(r['level'] == 'low' for r in disasters)} of {len(disasters)}")
    print(f"Normal photos marked Medium or higher:     {sum(r['level'] != 'low' for r in normal)} of {len(normal)}")
    print(f"Normal photos marked Critical:             {sum(r['level'] == 'critical' for r in normal)} of {len(normal)}")


if __name__ == '__main__':
    show(check_all())
