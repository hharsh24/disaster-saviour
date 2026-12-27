"""Settings for the app. The secret is never written in the code, because the code is public."""
import json
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
# Where the app keeps its data. On a hosting site, point DATA_DIR at a disk that is not wiped.
DATA_DIR = Path(os.environ.get('DATA_DIR') or BASE_DIR)
PHOTOS_DIR = DATA_DIR / 'photos'
SETTINGS_FILE = DATA_DIR / 'local_settings.json'

DATA_DIR.mkdir(parents=True, exist_ok=True)
PHOTOS_DIR.mkdir(exist_ok=True)


def _saved_secret_key():
    """Read the key from local_settings.json. The first time, make a new random one."""
    values = json.loads(SETTINGS_FILE.read_text(encoding='utf-8')) if SETTINGS_FILE.exists() else {}
    if 'secret_key' not in values:
        values['secret_key'] = secrets.token_hex(32)
        SETTINGS_FILE.write_text(json.dumps(values, indent=2), encoding='utf-8')
    return values['secret_key']


# Signs the login cookie, so nobody can change what is in it.
SECRET_KEY = os.environ.get('SECRET_KEY') or _saved_secret_key()
# Set HTTPS_ONLY=1 when the site runs on https, so the login cookie is never sent without it.
HTTPS_ONLY = os.environ.get('HTTPS_ONLY') == '1'
