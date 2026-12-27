"""Photos, positions, and what happens when the AI does not work."""
import io

import pytest
from conftest import command, make_photo, send_photo
from PIL import Image

from ml.photo import open_photo


def test_broken_ai_never_says_nobody_is_there(client, ai):
    ai.broken = True
    answer = send_photo(client)
    assert answer.status_code == 503
    assert 'NOT checked' in answer.json()['detail']
    assert command(client)['waiting'] == []     # nothing was saved


def test_no_position_is_refused_and_never_invented(client):
    answer = send_photo(client, lat=None)
    assert answer.status_code == 400 and 'no GPS' in answer.json()['detail']
    assert command(client)['waiting'] == []


def test_gps_in_the_photo_is_used(client):
    answer = send_photo(client, lat=None, photo=make_photo(gps=(-12, 77))).json()
    assert (answer['zone']['lat'], answer['zone']['long'], answer['place_from']) == (-12, 77, 'photo')
    answer = send_photo(client, lat=50, long=50, photo=make_photo(gps=(13, -80))).json()
    assert (answer['zone']['lat'], answer['zone']['long']) == (13, -80)     # better than the map click


@pytest.mark.parametrize('kind', ['JPEG', 'MPO', 'PNG', 'WEBP'])
def test_every_photo_type_we_promise_works(client, kind):
    file = io.BytesIO()
    extra = {'save_all': True, 'append_images': [Image.new('RGB', (80, 60))]} if kind == 'MPO' else {}
    Image.new('RGB', (80, 60), 'gray').save(file, kind, **extra)
    assert send_photo(client, photo=file.getvalue()).status_code == 200


def test_gps_of_zero_means_no_signal(client):
    assert send_photo(client, lat=None, photo=make_photo(gps=(0, 0))).status_code == 400


@pytest.mark.parametrize('lat, long', [(999, 77), (28, 181), ('nan', 77), (28, 'inf')])
def test_impossible_positions_are_refused(client, lat, long):
    assert send_photo(client, lat, long).status_code == 400


@pytest.mark.parametrize('content', [b'', b'hello', b'<svg onload=alert(1)>', make_photo()[:200]])
def test_files_that_are_not_photos(client, content):
    files = {'file': ('photo.jpg', content, 'image/jpeg')}
    assert client.post('/api/detect', data={'lat': 1, 'long': 1}, files=files).status_code == 400


def test_no_file(client):
    assert client.post('/api/detect', data={'lat': 1, 'long': 1}).status_code == 400


def test_sideways_photo_is_turned():
    image, _ = open_photo(make_photo(size=(80, 60), turned=True))
    assert image.size == (60, 80)


def test_big_photo_is_made_smaller():
    image, _ = open_photo(make_photo(size=(4000, 3000)))
    assert image.size == (1600, 1200)


def test_photo_is_kept_and_hidden_data_is_removed(client, visitor, ai):
    ai.sees(1, 'flood')
    answer = send_photo(client, photo=make_photo(gps=(12, 77))).json()
    photos = client.get(f"/api/zone/{answer['zone']['id']}/photos").json()['photos']
    assert len(photos) == 1 and photos[0]['added_by'] == 'asha'
    assert photos[0]['found']['damage'][0]['name'] == 'flood'
    saved = client.get(photos[0]['photo'])
    image = Image.open(io.BytesIO(saved.content))
    assert image.size == (80, 60) and not image.getexif()
    client.post('/api/logout')
    assert client.get(photos[0]['photo']).status_code == 401
