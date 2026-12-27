"""The team's side: see the job, say who was saved, get the next job."""
import pytest
from conftest import command, join, new_browser, order, send_photo


@pytest.fixture
def zone_id(client, ai):
    ai.sees(10, 'landslide')
    return send_photo(client).json()['zone']['id']


@pytest.fixture
def team_id(rescuer):
    return rescuer.get('/api/my-team').json()['team']['id']


@pytest.fixture
def on_the_job(client, rescuer, team_id, zone_id):
    """The coordinator has sent Alpha to the zone."""
    assert order(client, (team_id, zone_id)).status_code == 200


def finish(browser, zone_id, result='saved', saved=0, people_left=0):
    return browser.post('/api/my-team/finish', json={'zone_id': zone_id, 'result': result, 'saved': saved, 'people_left': people_left})


def test_see_the_job_and_the_way(client, rescuer, on_the_job, zone_id):
    seen = rescuer.get('/api/my-team').json()
    assert (seen['job']['id'], seen['job']['people'], seen['job']['damage']) == (zone_id, 10, 'severe')
    assert seen['way'] == {'metres': pytest.approx(11_132, abs=5), 'direction': 'north'}
    photo = rescuer.get(f'/api/zone/{zone_id}/photos').json()['photos'][0]
    assert rescuer.get(photo['photo']).status_code == 200


def test_no_job_yet(rescuer):
    seen = rescuer.get('/api/my-team').json()
    assert seen['job'] is None and seen['way'] is None


def test_a_new_team_sees_the_zones_until_it_has_a_place(client, zone_id):
    phone = join(new_browser(), 'Boat')
    assert [zone['id'] for zone in phone.get('/api/my-team').json()['zones']] == [zone_id]
    phone.post('/api/my-team/position', json={'lat': 28.5, 'long': 77.2})
    assert phone.get('/api/my-team').json()['zones'] == []


def test_everyone_is_saved(client, rescuer, on_the_job, zone_id):
    team = finish(rescuer, zone_id, saved=10).json()
    assert (team['zone_id'], team['lat']) == (None, 28.6)       # no job, and standing at that place
    zone = command(client)['closed'][0]
    assert (zone['status'], zone['saved']) == ('rescued', 10)


def test_people_are_left_so_the_plan_sends_help_for_them(client, rescuer, on_the_job, zone_id):
    client.post('/api/teams', json={'name': 'Boat', 'carries': 6, 'lat': 28.59, 'long': 77.2})
    finish(rescuer, zone_id, saved=6, people_left=4)
    seen = command(client)
    assert (seen['waiting'][0]['people'], seen['waiting'][0]['saved']) == (4, 6)
    assert (seen['steps'][0]['zone_id'], seen['steps'][0]['people']) == (zone_id, 4)


def test_saved_people_are_counted_over_many_trips(client, rescuer, on_the_job, team_id, zone_id):
    finish(rescuer, zone_id, saved=6, people_left=4)
    rescuer.post('/api/my-team/ready')
    order(client, (team_id, zone_id))
    finish(rescuer, zone_id, saved=4)
    assert command(client)['closed'][0]['saved'] == 10
    client.patch(f'/api/zone/{zone_id}', json={'status': 'pending'})        # the last answer was a mistake
    assert (command(client)['waiting'][0]['saved'], command(client)['waiting'][0]['people']) == (6, 4)


def test_two_teams_at_one_place_both_say_who_they_saved(client, rescuer, on_the_job, zone_id):
    boat = join(new_browser(), 'Boat')
    boat.post('/api/my-team/position', json={'lat': 28.5, 'long': 77.2})
    order(client, (boat.get('/api/my-team').json()['team']['id'], zone_id))
    assert rescuer.get('/api/my-team').json()['other_teams'] == ['Boat']

    finish(rescuer, zone_id, saved=6)
    assert boat.get('/api/my-team').json()['job']['status'] == 'rescued'        # closed, but Boat has not answered yet
    assert finish(boat, zone_id, 'false_alarm').status_code == 200              # must not undo the rescue
    assert command(client)['closed'][0]['status'] == 'rescued'


def test_the_second_team_adds_its_number_or_opens_the_place_again(client, rescuer, on_the_job, zone_id):
    boat = join(new_browser(), 'Boat')
    boat.post('/api/my-team/position', json={'lat': 28.5, 'long': 77.2})
    order(client, (boat.get('/api/my-team').json()['team']['id'], zone_id))
    finish(rescuer, zone_id, saved=6)
    finish(boat, zone_id, saved=2, people_left=2)       # Boat sees two more people
    zone = command(client)['waiting'][0]
    assert (zone['saved'], zone['people']) == (8, 2)


def test_a_full_team_gets_no_new_job_until_it_is_ready(client, rescuer, on_the_job, team_id, zone_id):
    finish(rescuer, zone_id, saved=6, people_left=4)
    seen = command(client)
    assert seen['steps'] == [] and seen['still_waiting'][0]['people'] == 4
    assert order(client, (team_id, zone_id)).status_code == 409
    rescuer.post('/api/my-team/ready')
    assert command(client)['steps'][0]['team_id'] == team_id
    assert order(client, (team_id, zone_id)).status_code == 200


def test_the_next_job_waits_for_the_coordinator(client, rescuer, on_the_job, ai, team_id, zone_id):
    ai.sees(2)
    next_zone = send_photo(client, lat=28.7).json()['zone']['id']
    finish(rescuer, zone_id, saved=10)
    rescuer.post('/api/my-team/ready')
    assert rescuer.get('/api/my-team').json()['job'] is None        # suggested, but nobody decided yet
    step = command(client)['steps'][0]
    assert (step['team_id'], step['zone_id']) == (team_id, next_zone)
    order(client, (team_id, next_zone))
    assert rescuer.get('/api/my-team').json()['job']['id'] == next_zone


def test_the_coordinator_can_say_that_a_team_is_ready(client, rescuer, on_the_job, team_id, zone_id):
    finish(rescuer, zone_id, saved=6, people_left=4)
    assert client.post(f'/api/team/{team_id}/ready').json()['is_ready'] is True
    assert len(command(client)['steps']) == 1


def test_false_alarm(client, rescuer, on_the_job, zone_id):
    assert finish(rescuer, zone_id, 'false_alarm').json()['is_ready'] is True       # nobody on board
    assert command(client)['closed'][0]['status'] == 'false_alarm'
    assert rescuer.get('/api/my-team').json()['job'] is None


def test_nobody_is_there_any_more(client, rescuer, on_the_job, team_id, zone_id):
    """Six people were saved here before, so this is not a false alarm."""
    finish(rescuer, zone_id, saved=6, people_left=4)
    rescuer.post('/api/my-team/ready')
    order(client, (team_id, zone_id))
    finish(rescuer, zone_id, 'false_alarm')
    assert (command(client)['closed'][0]['status'], command(client)['closed'][0]['saved']) == ('rescued', 6)


def test_a_team_cannot_finish_a_job_it_does_not_have(client, rescuer, on_the_job, ai, zone_id, team_id):
    ai.sees(1)
    other = send_photo(client, lat=20).json()['zone']['id']
    assert finish(rescuer, other).status_code == 409
    order(client, (team_id, other, zone_id))        # the job changed
    assert finish(rescuer, zone_id).status_code == 409
    assert len(command(client)['waiting']) == 2


def test_sending_the_same_answer_twice_counts_once(client, rescuer, on_the_job, zone_id):
    """The phone sends a kept answer again if it never heard that the first one arrived."""
    assert [finish(rescuer, zone_id, saved=10).status_code for _ in range(2)] == [200, 409]
    assert command(client)['closed'][0]['saved'] == 10


@pytest.mark.parametrize('wrong', [{'people_left': -1}, {'people_left': 10001}, {'people_left': 'many'}, {'saved': -1}, {'saved': 10001}])
def test_impossible_numbers_of_people(client, rescuer, on_the_job, zone_id, wrong):
    assert finish(rescuer, zone_id, **wrong).status_code in (400, 422)
    assert (command(client)['waiting'][0]['people'], command(client)['waiting'][0]['saved']) == (10, 0)


def test_a_team_updates_its_own_place(client, rescuer):
    assert rescuer.post('/api/my-team/position', json={'lat': 12, 'long': 77}).json()['lat'] == 12
    assert rescuer.post('/api/my-team/position', json={'lat': 99, 'long': 77}).status_code == 400
    assert command(client)['teams'][0]['lat'] == 12
