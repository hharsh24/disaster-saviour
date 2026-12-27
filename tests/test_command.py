"""The coordinator's side: the suggestion, the decision of a person, and managing teams."""
import datetime
import threading

import pytest
from conftest import command, join, new_browser, order, send_photo

from database import SessionLocal
from models_db import LoginSession, now


def add(client, name='Alpha', carries=6, lat=28.5, long=77.2):
    return client.post('/api/teams', json={'name': name, 'carries': carries, 'lat': lat, 'long': long})


@pytest.fixture
def zone_id(client, ai):
    ai.sees(2, 'landslide')
    return send_photo(client).json()['zone']['id']


def test_the_suggestion_says_who_goes_where_and_why(client, zone_id):
    team_id = add(client).json()['id']
    step = command(client)['steps'][0]
    assert (step['team_id'], step['zone_id'], step['from_zone_id'], step['people']) == (team_id, zone_id, None, 2)
    assert step['points'] == {'people': 40.0, 'damage': 40, 'total': 80.0}
    assert (step['way']['metres'], step['way']['direction']) == (pytest.approx(11_132, abs=5), 'north')


def test_nothing_is_ever_sent_or_closed_without_a_person(client, ai):
    """Photos arrive, teams join and get ready. The app may only suggest."""
    phone = join(new_browser())
    phone.post('/api/my-team/position', json={'lat': 28.5, 'long': 77.2})
    for lat, seen in ((28.6, (9, 'landslide')), (28.7, (0,)), (28.6, (0,))):
        ai.sees(*seen)
        send_photo(client, lat=lat)
        phone.post('/api/my-team/ready')
        add(client, f'Team {len(command(client)["teams"])}')
    seen = command(client)
    assert seen['steps'] and all(team['zone_id'] is None for team in seen['teams'])
    assert len(seen['waiting']) == 2 and seen['closed'] == []


def test_team_goes_and_is_free_after_the_rescue(client, zone_id):
    team_id = add(client).json()['id']
    assert order(client, (team_id, zone_id)).status_code == 200
    seen = command(client)
    assert (seen['teams'][0]['zone_id'], seen['teams'][0]['sent_by'], seen['steps']) == (zone_id, 'asha', [])
    client.patch(f'/api/zone/{zone_id}', json={'status': 'rescued'})
    team = command(client)['teams'][0]
    assert (team['zone_id'], team['lat'], team['long']) == (None, 28.6, 77.2)      # it is at the zone now


def test_false_alarm_frees_the_team_where_it_was(client, zone_id):
    order(client, (add(client).json()['id'], zone_id))
    client.patch(f'/api/zone/{zone_id}', json={'status': 'false_alarm'})
    team = command(client)['teams'][0]
    assert (team['zone_id'], team['lat']) == (None, 28.5)


# ---------- Send all ----------

@pytest.fixture
def two_zones_two_teams(client, ai, zone_id):
    ai.sees(1, 'fire')
    other_zone = send_photo(client, lat=28.7).json()['zone']['id']
    return zone_id, other_zone, add(client, 'Alpha').json()['id'], add(client, 'Boat', lat=28.8).json()['id']


def test_send_all_teams_with_one_press(client, two_zones_two_teams):
    steps = command(client)['steps']
    assert len(steps) == 2
    order(client, *[(step['team_id'], step['zone_id']) for step in steps])
    assert all(team['zone_id'] for team in command(client)['teams'])


def test_send_all_is_all_or_nobody(client, two_zones_two_teams):
    """The plan changed after the coordinator looked at it. They must look again."""
    zone, other_zone, alpha, boat = two_zones_two_teams
    client.patch(f'/api/zone/{other_zone}', json={'status': 'rescued'})
    answer = order(client, (alpha, zone), (boat, other_zone))
    assert answer.status_code == 409 and 'nobody was sent' in answer.json()['detail']
    assert [team['zone_id'] for team in command(client)['teams']] == [None, None]


def test_a_team_cannot_be_sent_to_two_places(client, two_zones_two_teams):
    zone, other_zone, alpha, _ = two_zones_two_teams
    assert order(client, (alpha, zone)).status_code == 200
    assert order(client, (alpha, other_zone)).status_code == 409             # somebody still saw it as free
    assert command(client)['teams'][0]['zone_id'] == zone
    assert order(client, (alpha, other_zone, zone)).status_code == 200       # moving on purpose


def test_many_people_press_send_at_the_same_moment(client, two_zones_two_teams):
    zone, other_zone, alpha, _ = two_zones_two_teams
    answers = []
    presses = [threading.Thread(target=lambda place=place: answers.append(order(client, (alpha, place)).status_code))
               for place in (zone, other_zone) * 4]
    for press in presses:
        press.start()
    for press in presses:
        press.join()
    assert sorted(answers) == [200] + [409] * 7


def test_cannot_send_to_a_closed_or_missing_zone(client, zone_id):
    team_id = add(client).json()['id']
    client.patch(f'/api/zone/{zone_id}', json={'status': 'rescued'})
    assert order(client, (team_id, zone_id)).status_code == 409
    assert order(client, (team_id, 999)).status_code == order(client, (999, zone_id)).status_code == 404


def test_a_team_without_a_place_gets_no_job(client, zone_id):
    phone = join(new_browser())
    seen = command(client)
    assert seen['steps'] == [] and seen['teams'][0]['lat'] is None
    assert order(client, (seen['teams'][0]['id'], zone_id)).status_code == 409
    phone.post('/api/my-team/position', json={'lat': 28.5, 'long': 77.2})
    assert len(command(client)['steps']) == 1


# ---------- The person has the last word ----------

def test_the_coordinator_can_choose_another_team(client, two_zones_two_teams):
    zone, _, alpha, boat = two_zones_two_teams
    assert next(step for step in command(client)['steps'] if step['zone_id'] == zone)['team_id'] == alpha
    choices = client.get(f'/api/zone/{zone}/teams').json()['teams']
    assert [choice['team_id'] for choice in choices] == [alpha, boat]       # nearest first
    assert order(client, (boat, zone)).status_code == 200
    seen = command(client)
    assert {team['name']: team['zone_id'] for team in seen['teams']} == {'Alpha': None, 'Boat': zone}
    assert seen['log'][0]['text'] == 'Boat was sent to zone 1 by asha. This was an own choice, not the suggestion.'


def test_following_the_suggestion_is_not_logged_as_an_own_choice(client, two_zones_two_teams):
    order(client, *[(step['team_id'], step['zone_id']) for step in command(client)['steps']])
    assert not any('own choice' in line['text'] for line in command(client)['log'])


def test_only_teams_that_can_go_are_offered(client, two_zones_two_teams):
    zone, other_zone, alpha, boat = two_zones_two_teams
    join(new_browser(), 'No place yet')
    order(client, (alpha, zone))
    assert [choice['team_id'] for choice in client.get(f'/api/zone/{zone}/teams').json()['teams']] == [boat]
    offered = client.get(f'/api/zone/{other_zone}/teams').json()['teams']
    assert {choice['team_id']: choice['from_zone_id'] for choice in offered} == {alpha: zone, boat: None}


def correct(client, zone_id, people, damage):
    return client.post(f'/api/zone/{zone_id}/correct', json={'people': people, 'damage': damage})


def test_the_coordinator_can_correct_the_ai(client, ai):
    """The AI saw nothing, but a person sees eight people on a roof."""
    ai.sees(0, 'flood')
    zone_id = send_photo(client).json()['zone']['id']
    answer = correct(client, zone_id, 8, 'severe').json()
    assert (answer['people'], answer['damage'], answer['level'], answer['corrected_by']) == (8, 'severe', 'critical', 'asha')
    assert command(client)['log'][0]['text'] == 'asha corrected zone 1: 8 people, severe damage. Before: 0 people, moderate damage.'
    assert correct(client, zone_id, 0, 'none').json()['level'] == 'low'         # down works too


def test_a_new_photo_can_still_raise_a_corrected_place(client, ai, zone_id):
    correct(client, zone_id, 0, 'none')
    ai.sees(3)
    zone = send_photo(client).json()['zone']
    assert (zone['people'], zone['corrected_by']) == (3, None)


def test_bad_corrections(client, zone_id):
    for people, damage in ((-1, 'none'), (10001, 'none'), (1, 'huge')):
        assert correct(client, zone_id, people, damage).status_code in (400, 422)
    client.patch(f'/api/zone/{zone_id}', json={'status': 'rescued'})
    assert correct(client, zone_id, 1, 'none').status_code == 409
    assert correct(client, 999, 1, 'none').status_code == 404


# ---------- Teams ----------

def test_call_back_move_and_remove(client, zone_id):
    team_id = add(client).json()['id']
    order(client, (team_id, zone_id))
    assert client.delete(f'/api/team/{team_id}').status_code == 409        # it is working
    assert client.post(f'/api/team/{team_id}/call-back').json()['zone_id'] is None
    assert client.patch(f'/api/team/{team_id}', json={'lat': 12, 'long': 77}).json()['lat'] == 12
    assert client.patch(f'/api/team/{team_id}', json={'lat': 999, 'long': 77}).status_code == 400
    assert client.delete(f'/api/team/{team_id}').status_code == 200
    assert command(client)['teams'] == []


@pytest.mark.parametrize('bad', [{'name': '  '}, {'carries': 0}, {'lat': 95}])
def test_bad_teams(client, bad):
    assert add(client, **bad).status_code == 400


def test_same_name_is_refused(client):
    assert add(client, 'Alpha').status_code == 200
    assert add(client, 'alpha').status_code == 400


def test_a_removed_team_is_out_even_if_the_next_team_gets_its_number(client, rescuer):
    old_id = command(client)['teams'][0]['id']
    client.delete(f'/api/team/{old_id}')
    assert add(client, 'New').json()['id'] == old_id        # the database uses the number again
    assert rescuer.get('/api/my-team').status_code == 401


def test_the_coordinator_sees_which_team_must_be_called(client, rescuer):
    add(client, 'No phone')
    assert [team['contact'] for team in command(client)['teams']] == ['now', 'never']
    with SessionLocal() as db:
        db.query(LoginSession).filter(LoginSession.team_id.isnot(None)).update(
            {'last_seen': now() - datetime.timedelta(minutes=10)})
        db.commit()
    assert command(client)['teams'][0]['contact'] == 'lost'


def test_the_log_tells_the_story(client, rescuer, zone_id):
    order(client, (command(client)['teams'][0]['id'], zone_id))
    rescuer.post('/api/my-team/finish', json={'zone_id': zone_id, 'result': 'saved', 'saved': 2})
    assert [line['text'] for line in command(client)['log']] == [
        'Alpha saved 2 people at zone 1. Nobody is left there.',
        'Alpha was sent to zone 1 by asha.',
        'asha added a photo of a new place: zone 1.',
        'Alpha joined.',
        'asha started this rescue.',
    ]
