"""The two doors: a coordinator starts a rescue, a team joins with the pass key. Strangers stay out."""
import base64
import json

import itsdangerous
import pytest
from conftest import KEY, command, join, new_browser, order, send_photo, start
from sqlalchemy import text

from auth import hash_password
from database import SessionLocal, engine, prepare_database
from models_db import User

GOOD = {'username': 'ravi', 'password': 'blue-lamp-33', 'pass_key': 'mango-1234-tent'}


def try_start(browser, **changes):
    return browser.post('/api/start', json={**GOOD, **changes})


# ---------- Coordinator ----------

def test_the_first_page_has_two_doors(visitor):
    page = visitor.get('/').text
    assert 'href="/coordinator"' in page and 'href="/team"' in page
    assert visitor.get('/coordinator').status_code == visitor.get('/team').status_code == 200


def test_start_a_rescue_and_come_back_later(visitor):
    assert try_start(visitor).json()['first_page'] == '/command'
    assert command(visitor)['pass_key'] == GOOD['pass_key']
    visitor.post('/api/logout')
    assert visitor.get('/api/command').status_code == 401
    assert visitor.post('/api/login', json=GOOD).json()['first_page'] == '/command'
    assert command(visitor)['pass_key'] == GOOD['pass_key']


@pytest.mark.parametrize('changes', [
    {'username': 'ab'}, {'username': '<img src=x>'}, {'password': 'short'}, {'password': 'x' * 73},
    {'username': 'greenhill', 'password': 'greenhill'}, {'pass_key': 'short'}, {'pass_key': 'x' * 31},
    {'password': 'Mango-1234-Tent'},        # the teams would know the coordinator's password
])
def test_bad_starts(visitor, changes):
    assert try_start(visitor, **changes).status_code == 400


def test_names_and_pass_keys_are_used_once(client):
    assert 'taken' in try_start(new_browser(), username='ASHA').json()['detail']
    assert try_start(new_browser(), pass_key=KEY.upper()).status_code == 400


def test_the_pass_key_is_not_a_password_for_the_coordinator(client):
    assert new_browser().post('/api/login', json={'username': 'asha', 'password': KEY}).status_code == 400


def test_no_default_admin(client):
    admin = {'username': 'admin', 'password': 'admin'}
    assert new_browser().post('/api/login', json=admin).status_code == 400
    with SessionLocal() as db:      # an account left by an old version
        db.add(User(username='admin', hashed_password=hash_password('admin'), operation_id=1))
        db.commit()
    assert new_browser().post('/api/login', json=admin).status_code == 400


# ---------- Team ----------

def test_a_team_joins_with_the_pass_key(client):
    phone = new_browser()
    assert phone.post('/api/check-pass-key', json={'pass_key': f' {KEY.upper()} '}).status_code == 200
    join(phone, 'Boat 1', carries=8)
    team = command(client)['teams'][0]
    assert (team['name'], team['carries'], team['contact']) == ('Boat 1', 8, 'now')
    assert phone.get('/').url.path == '/my-team'


def test_a_wrong_pass_key_does_not_work(client):
    for address, more in (('/api/check-pass-key', {}), ('/api/join', {'name': 'X', 'carries': 1})):
        assert new_browser().post(address, json={'pass_key': 'river-0000-boat', **more}).status_code == 400
    assert command(client)['teams'] == []


def test_a_second_phone_of_the_same_team(client, rescuer):
    form = {'pass_key': KEY, 'name': 'ALPHA', 'carries': 6}
    assert new_browser().post('/api/join', json=form).status_code == 409        # another team, or the same one?
    second = join(new_browser(), 'alpha', is_our_team=True)
    assert second.get('/api/my-team').json()['team'] == rescuer.get('/api/my-team').json()['team']
    assert len(command(client)['teams']) == 1


@pytest.mark.parametrize('bad', [{'name': '  '}, {'name': 'x' * 31}, {'carries': 0}, {'carries': 501}])
def test_bad_teams(client, bad):
    assert new_browser().post('/api/join', json={'pass_key': KEY, 'name': 'X', 'carries': 6, **bad}).status_code == 400


def test_a_new_pass_key_stops_the_old_one(client, rescuer):
    assert client.put('/api/pass-key', json={'pass_key': 'short'}).status_code == 400
    assert client.put('/api/pass-key', json={'pass_key': 'New-Key-99'}).status_code == 200
    assert new_browser().post('/api/check-pass-key', json={'pass_key': KEY}).status_code == 400
    assert new_browser().post('/api/check-pass-key', json={'pass_key': 'new-key-99'}).status_code == 200
    assert rescuer.get('/api/my-team').status_code == 200       # a team that is already in stays in


# ---------- Guessing ----------

def test_password_guessing_is_stopped(client):
    browser = new_browser()
    wrong = {'username': 'asha', 'password': 'guess-guess'}
    assert [browser.post('/api/login', json=wrong).status_code for _ in range(6)] == [400] * 5 + [429]
    assert browser.post('/api/login', json={**wrong, 'password': 'green-hill-22'}).status_code == 429


def test_pass_key_guessing_is_stopped(client):
    browser = new_browser()
    answers = [browser.post('/api/check-pass-key', json={'pass_key': f'guess-{i}'}).status_code for i in range(6)]
    assert answers == [400] * 5 + [429]
    assert browser.post('/api/join', json={'pass_key': KEY, 'name': 'X', 'carries': 1}).status_code == 429


def test_starting_a_rescue_is_not_a_way_to_guess_pass_keys(client):
    """'Choose a different pass key' tells that the key exists, so it counts as a guess."""
    answers = [try_start(new_browser(), pass_key=KEY).status_code for _ in range(6)]
    assert answers == [400] * 5 + [429]


# ---------- Who sees what ----------

def test_strangers_see_nothing(visitor):
    for address in ('/api/command', '/api/my-team', '/api/zone/1/photos', '/api/photo/1'):
        assert visitor.get(address).status_code == 401
    for address in ('/api/detect', '/api/teams', '/api/my-team/ready', '/api/team/1/ready'):
        assert visitor.post(address).status_code == 401
    assert order(visitor, (1, 1)).status_code == 401
    assert visitor.patch('/api/zone/1', json={'status': 'rescued'}).status_code == 401
    for page in ('/command', '/zones', '/teams', '/my-team', '/upload'):
        assert visitor.get(page, follow_redirects=False).headers['location'] == '/'


def test_a_team_cannot_do_the_work_of_the_coordinator(rescuer):
    tries = [
        rescuer.get('/api/command'), order(rescuer, (1, 1)),
        rescuer.get('/api/zone/1/teams'), rescuer.post('/api/zone/1/correct', json={'people': 0, 'damage': 'none'}),
        rescuer.put('/api/pass-key', json={'pass_key': 'my-own-key'}),
        rescuer.patch('/api/zone/1', json={'status': 'rescued'}),
        rescuer.post('/api/teams', json={'name': 'B', 'carries': 1, 'lat': 1, 'long': 1}),
        rescuer.post('/api/team/1/call-back'), rescuer.post('/api/team/1/ready'),
        rescuer.patch('/api/team/1', json={'lat': 1, 'long': 1}), rescuer.delete('/api/team/1'),
    ]
    assert [answer.status_code for answer in tries] == [403] * len(tries)


def test_everyone_gets_their_own_page(client, rescuer):
    for page in ('/', '/team', '/coordinator', '/command', '/zones', '/teams'):
        assert rescuer.get(page).url.path == '/my-team'
    for page in ('/', '/team', '/coordinator', '/my-team'):
        assert client.get(page).url.path == '/command'
    assert client.get('/api/my-team').status_code == 403


def test_two_rescues_do_not_see_each_other(client, rescuer, ai):
    ai.sees(3)
    photo = send_photo(client).json()
    other = start(new_browser(), 'kabir', 'tiger-9999-lake')
    seen = command(other)
    assert (seen['waiting'], seen['teams'], [line['text'] for line in seen['log']]) == ([], [], ['kabir started this rescue.'])

    zone, team = photo['zone']['id'], command(client)['teams'][0]['id']
    assert other.get(f'/api/zone/{zone}/photos').status_code == 404
    assert other.get(photo['report']['photo']).status_code == 404
    assert other.patch(f'/api/zone/{zone}', json={'status': 'rescued'}).status_code == 404
    assert other.delete(f'/api/team/{team}').status_code == 404
    assert other.get(f'/api/zone/{zone}/teams').status_code == 404
    assert other.post(f'/api/zone/{zone}/correct', json={'people': 0, 'damage': 'none'}).status_code == 404
    assert order(other, (team, zone)).status_code == 404

    ai.sees(1)      # a photo of the same place, in the other rescue
    assert (send_photo(other).json()['what_happened'], command(other)['waiting'][0]['number']) == ('added', 1)
    assert command(client)['waiting'][0]['people'] == 3
    join(new_browser(), 'Alpha', pass_key='tiger-9999-lake')       # the same team name is fine there


# ---------- Cookies ----------

def test_cookie_made_with_the_old_public_key_is_refused(client):
    data = base64.b64encode(json.dumps({'user': 'asha', 'session_db_id': 1, 'token': 'x'}).encode())
    forged = itsdangerous.TimestampSigner('super-secret-hackathon-key').sign(data).decode()
    assert new_browser().get('/api/command', headers={'Cookie': f'session={forged}'}).status_code == 401


def test_copied_cookie_stops_working_after_sign_out(client):
    copied = client.cookies['session']
    client.post('/api/logout')
    assert new_browser().get('/api/command', headers={'Cookie': f'session={copied}'}).status_code == 401


def test_deleted_account_goes_to_the_doors_without_a_loop(client):
    with SessionLocal() as db:
        db.query(User).delete()
        db.commit()
    answer = client.get('/command')
    assert answer.url.path == '/' and answer.status_code == 200


# ---------- Other ----------

def test_health_says_if_the_ai_works(visitor):
    assert visitor.get('/health').json()['ai'] in ('loading', 'ready', 'failed')


def test_a_database_from_the_first_version_still_opens(visitor):
    """It has fewer columns, no pass keys, and used the word 'minor'."""
    with engine.begin() as connection:
        for table in ('login_sessions', 'zones', 'users', 'teams', 'operations'):
            connection.exec_driver_sql(f'DROP TABLE {table}')
        connection.exec_driver_sql('CREATE TABLE login_sessions (id INTEGER PRIMARY KEY, username VARCHAR, login_time DATETIME, is_active BOOLEAN)')
        connection.exec_driver_sql("INSERT INTO login_sessions (username, is_active) VALUES ('old', 1)")
        connection.exec_driver_sql('CREATE TABLE zones (id INTEGER PRIMARY KEY, lat FLOAT, long FLOAT, victim_count INTEGER, severity_label VARCHAR, status VARCHAR, timestamp DATETIME)')
        connection.exec_driver_sql("INSERT INTO zones (lat, long, victim_count, severity_label, status) VALUES (1, 1, 2, 'minor', 'pending'), (2, 2, 5, 'severe', 'rescued')")
        connection.exec_driver_sql('CREATE TABLE teams (id INTEGER PRIMARY KEY, name VARCHAR UNIQUE NOT NULL, lat FLOAT NOT NULL)')
        connection.exec_driver_sql('CREATE TABLE users (id INTEGER PRIMARY KEY, username VARCHAR, hashed_password VARCHAR)')
        connection.execute(text('INSERT INTO users (username, hashed_password) VALUES (:name, :password)'),
                           {'name': 'old', 'password': hash_password('old-password-1')})
    prepare_database()
    prepare_database()      # running it twice must be safe
    assert visitor.get('/api/command').status_code == 401
    assert visitor.post('/api/login', json={'username': 'old', 'password': 'old-password-1'}).status_code == 200
    seen = command(visitor)
    assert [(zone['number'], zone['people'], zone['damage'], zone['photos']) for zone in seen['waiting']] == [(1, 2, 'none', 0)]
    assert [(zone['number'], zone['saved']) for zone in seen['closed']] == [(2, 5)]
    join(new_browser(), pass_key=seen['pass_key'])


def test_a_database_with_the_old_automatic_switch_still_works(client):
    """The switch was a required column, so without the upgrade nobody could start a new rescue."""
    with engine.begin() as connection:
        connection.exec_driver_sql('ALTER TABLE operations ADD COLUMN auto_send BOOLEAN NOT NULL DEFAULT 1')
    prepare_database()
    start(new_browser(), name='ravi', pass_key='second-rescue-1')
    assert command(client)['pass_key'] == KEY       # the first rescue is still there
