"""What happens to a place when photos arrive, and when people make decisions."""
from types import SimpleNamespace

import pytest
from conftest import command, send_photo

from zones import metres_between, way


def test_new_photo_adds_a_zone(client, ai):
    ai.sees(2, 'landslide')
    answer = send_photo(client).json()
    assert (answer['what_happened'], answer['zone']['photos']) == ('added', 1)
    zone = command(client)['waiting'][0]
    assert (zone['people'], zone['damage'], zone['level'], zone['photos']) == (2, 'severe', 'critical', 1)


def test_empty_photo_does_not_erase_people(client, ai):
    ai.sees(6, 'flood')
    send_photo(client)
    ai.sees(0)
    assert send_photo(client).json()['what_happened'] == 'updated'
    zone = command(client)['waiting'][0]
    assert (zone['people'], zone['damage'], zone['newest_photo_people']) == (6, 'moderate', 0)


def test_two_photos_do_not_count_the_same_people_twice(client, ai):
    for people in (3, 5, 4):
        ai.sees(people)
        send_photo(client)
    assert command(client)['waiting'][0]['people'] == 5


def test_rescued_place_comes_back_if_people_are_seen(client, ai):
    ai.sees(1, 'fire')
    zone_id = send_photo(client).json()['zone']['id']
    client.patch(f'/api/zone/{zone_id}', json={'status': 'rescued'})
    ai.sees(3)
    answer = send_photo(client).json()
    assert (answer['what_happened'], answer['zone']['id']) == ('reopened', zone_id)
    assert (answer['zone']['people'], answer['zone']['damage']) == (3, 'none')      # only what is there now


def test_rescued_place_stays_closed_if_nothing_is_seen(client, ai):
    ai.sees(1)
    zone_id = send_photo(client).json()['zone']['id']
    client.patch(f'/api/zone/{zone_id}', json={'status': 'rescued'})
    ai.sees(0)
    assert send_photo(client).json()['what_happened'] == 'still_closed'
    assert command(client)['waiting'] == [] and command(client)['closed'][0]['photos'] == 2


def test_false_alarm_and_undo(client, ai):
    ai.sees(0, 'landslide')
    zone_id = send_photo(client).json()['zone']['id']
    client.patch(f'/api/zone/{zone_id}', json={'status': 'false_alarm'})
    assert command(client)['closed'][0]['status'] == 'false_alarm'
    client.patch(f'/api/zone/{zone_id}', json={'status': 'pending'})
    assert command(client)['waiting'][0]['damage'] == 'severe'
    assert client.patch(f'/api/zone/{zone_id}', json={'status': 'anything'}).status_code == 422
    assert client.patch('/api/zone/999', json={'status': 'rescued'}).status_code == 404


def test_most_urgent_first(client, ai):
    for number, seen in enumerate([(0,), (10, 'landslide'), (0, 'flood'), (2, 'landslide')]):
        ai.sees(*seen)
        send_photo(client, lat=20 + number)
    assert [zone['people'] for zone in command(client)['waiting']] == [10, 2, 0, 0]
    assert command(client)['waiting'][2]['damage'] == 'moderate'


def test_more_than_eight_people_are_counted(client, ai):
    ai.sees(30)
    assert send_photo(client).json()['zone']['people'] == 30


def test_the_worst_damage_in_the_photo_counts(client, ai):
    ai.sees(0, 'fire', 'landslide')
    assert send_photo(client).json()['zone']['damage'] == 'severe'


def test_near_photos_are_one_place_and_far_photos_are_two(client, ai):
    send_photo(client, 28.6, 77.2)
    send_photo(client, 28.6001, 77.2001)     # about 15 metres away
    assert len(command(client)['waiting']) == 1
    send_photo(client, 28.6005, 77.2)        # about 55 metres away
    assert len(command(client)['waiting']) == 2


def test_a_mistake_can_be_undone_without_counting_people_twice(client, ai):
    ai.sees(4)
    zone_id = send_photo(client).json()['zone']['id']
    for _ in range(2):      # pressing twice must not count them twice
        client.patch(f'/api/zone/{zone_id}', json={'status': 'rescued'})
    assert command(client)['closed'][0]['saved'] == 4
    client.patch(f'/api/zone/{zone_id}', json={'status': 'pending'})
    assert (command(client)['waiting'][0]['people'], command(client)['waiting'][0]['saved']) == (4, 0)


@pytest.mark.parametrize('north, east, direction', [(1, 0, 'north'), (1, 1, 'north-east'), (0, -1, 'west'), (-1, 1, 'south-east')])
def test_directions_without_a_map(north, east, direction):
    here, there = SimpleNamespace(lat=0, long=0), SimpleNamespace(lat=north, long=east)
    assert way(here, there)['direction'] == direction


def test_distance():
    assert metres_between(28.6, 77.2, 28.6, 77.2) == 0
    assert metres_between(0, 0, 1, 0) == pytest.approx(111_320, rel=0.01)
    assert metres_between(60, 0, 60, 1) == pytest.approx(55_660, rel=0.01)      # east-west is shorter in the north
