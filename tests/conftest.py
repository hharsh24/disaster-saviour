"""Set up the tests. They use a temporary folder, so your real zones are never touched."""
import io
import os
import sys
import tempfile
from pathlib import Path

os.environ['DATA_DIR'] = tempfile.mkdtemp(prefix='disaster-saviour-test-')
os.environ['SECRET_KEY'] = 'only-for-tests'
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from fastapi.testclient import TestClient
from PIL import ExifTags, Image

import auth
import main
from database import Base, engine
from ml import inference


class FakeAi:
    """Stands in for the real AI, so a test can decide what the AI 'sees'."""

    def __init__(self):
        self.people, self.damage, self.broken = 0, [], False

    def sees(self, people=0, *damage):
        self.people, self.damage = people, damage

    def look(self, image):
        if self.broken:
            raise inference.AiNotReady('broken for this test')
        box = {'confidence': 0.9, 'box': [1, 1, 5, 5]}
        return {'people': [{'name': 'person', **box}] * self.people,
                'damage': [{'name': name, **box} for name in self.damage]}


@pytest.fixture
def ai(monkeypatch):
    fake = FakeAi()
    monkeypatch.setattr(inference, 'load_models', lambda: None)
    monkeypatch.setattr(inference, 'look_at_photo', fake.look)
    return fake


@pytest.fixture
def visitor(ai):
    """A browser where nobody is signed in, with an empty database."""
    auth._wrong_tries.clear()
    Base.metadata.drop_all(engine)
    with TestClient(main.app) as client:
        yield client


@pytest.fixture
def client(visitor):
    """A browser where the coordinator 'asha' has started a rescue."""
    return start(visitor)


@pytest.fixture
def rescuer(client):
    """Another browser: the phone of team Alpha, about 11 km south of the first zone."""
    phone = join(new_browser())
    assert phone.post('/api/my-team/position', json={'lat': 28.5, 'long': 77.2}).status_code == 200
    return phone


KEY = 'river-4821-boat'


def new_browser():
    return TestClient(main.app)


def start(browser, name='asha', pass_key=KEY):
    form = {'username': name, 'password': 'green-hill-22', 'pass_key': pass_key}
    assert browser.post('/api/start', json=form).json() == {'first_page': '/command'}
    return browser


def join(browser, name='Alpha', carries=6, pass_key=KEY, **more):
    form = {'pass_key': pass_key, 'name': name, 'carries': carries, **more}
    assert browser.post('/api/join', json=form).json() == {'first_page': '/my-team'}
    return browser


def command(client):
    """What the coordinator sees."""
    return client.get('/api/command').json()


def order(client, *orders):
    """Send teams. Each order is (team id, zone id) or (team id, zone id, the zone where it is now)."""
    names = ('team_id', 'zone_id', 'from_zone_id')
    return client.post('/api/send', json={'orders': [dict(zip(names, one)) for one in orders]})


def make_photo(gps=None, size=(80, 60), turned=False):
    """A small JPEG. gps is (lat, long) in whole degrees."""
    exif = Image.Exif()
    if gps:
        lat, long = gps
        place = exif.get_ifd(ExifTags.IFD.GPSInfo)
        place[ExifTags.GPS.GPSLatitudeRef] = 'N' if lat >= 0 else 'S'
        place[ExifTags.GPS.GPSLatitude] = (abs(lat), 0, 0)
        place[ExifTags.GPS.GPSLongitudeRef] = 'E' if long >= 0 else 'W'
        place[ExifTags.GPS.GPSLongitude] = (abs(long), 0, 0)
    if turned:
        exif[ExifTags.Base.Orientation] = 6
    file = io.BytesIO()
    Image.new('RGB', size, 'gray').save(file, 'JPEG', exif=exif)
    return file.getvalue()


def send_photo(client, lat=28.6, long=77.2, photo=None):
    data = {} if lat is None else {'lat': lat, 'long': long}
    return client.post('/api/detect', data=data, files={'file': ('photo.jpg', photo or make_photo(), 'image/jpeg')})
