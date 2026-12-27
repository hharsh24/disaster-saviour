"""Everything a coordinator can do: see the suggestion, decide, correct the AI and manage teams.

The app never sends a team or closes a place by itself. It only suggests, and a person decides.
"""
import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

import zones
from auth import Person, check_new_pass_key, get_coordinator
from database import get_db
from ml import inference
from models_db import Event, LoginSession, Team, Zone, now
from rescue import changes, find, free_teams_at, log, people, plan_of, send, set_free, teams_of, teams_that_can_go
from teams import MOST_PEOPLE, Position, check_position, check_team, find_by_name, team_as_json

LOG_LINES = 30
# A team page asks for news every 4 seconds. After this long without a sign, the phone is probably offline.
LOST_AFTER = datetime.timedelta(minutes=2)

command_router = APIRouter()


class Order(BaseModel):
    team_id: int
    zone_id: int
    from_zone_id: Optional[int] = None      # where the coordinator saw the team; empty if it was free


class Orders(BaseModel):
    orders: list[Order]


class Correction(BaseModel):
    people: int
    damage: Literal['none', 'moderate', 'severe']


class NewPassKey(BaseModel):
    pass_key: str


class ZoneChange(BaseModel):
    status: Literal['pending', 'rescued', 'false_alarm']


class NewTeam(Position):
    name: str
    carries: int


@command_router.get('/api/command')
def get_command(db: Session = Depends(get_db), person: Person = Depends(get_coordinator)):
    """Everything the coordinator pages show. They ask for this every 4 seconds."""
    operation = person.operation
    reports = zones.reports_by_zone(db, operation)

    def as_json(some_zones):
        return [zones.zone_as_json(zone, reports.get(zone.id, [])) for zone in some_zones]

    waiting = as_json(zones.waiting_zones(db, operation))
    closed = as_json(zones.zones_of(db, operation).filter(Zone.status != zones.WAITING).order_by(Zone.id.desc()))
    steps, still_waiting = plan_of(db, operation)
    seen = dict(db.query(LoginSession.team_id, func.max(LoginSession.last_seen)).filter(
        LoginSession.operation_id == operation.id, LoginSession.is_active, LoginSession.team_id.isnot(None),
    ).group_by(LoginSession.team_id).all())
    events = db.query(Event).filter(Event.operation_id == operation.id).order_by(Event.id.desc()).limit(LOG_LINES)
    return {
        'pass_key': operation.pass_key,
        'ai': inference.ai_status(),
        'steps': [step_as_json(step) for step in steps],
        'still_waiting': [{
            'zone_id': item['zone'].id,
            'people': item['people'],
            'points': zones.points_as_json(item['people'], item['zone'].severity_label),
        } for item in still_waiting],
        'waiting': waiting,
        'closed': closed,
        'teams': [{**team_as_json(team), **contact(seen.get(team.id))} for team in teams_of(db, operation)],
        'log': [{'text': event.text, 'time': zones.time_as_json(event.timestamp)} for event in events],
    }


def step_as_json(step):
    team, zone = step['team'], step['zone']
    return {
        'team_id': team.id,
        'zone_id': zone.id,
        'from_zone_id': step['from_zone_id'],
        'people': step['people'],
        'points': zones.points_as_json(step['people'], zone.severity_label),
        'way': zones.way(team, zone),
        'is_nearest': step['is_nearest'],
    }


def contact(last_seen):
    """Can this team see its job in the app, or must somebody call it?"""
    if last_seen is None:
        return {'contact': 'never'}
    if now() - last_seen < LOST_AFTER:
        return {'contact': 'now'}
    return {'contact': 'lost', 'last_seen': zones.time_as_json(last_seen)}


# ---------- Decisions ----------

@command_router.post('/api/send')
def send_teams(form: Orders, db: Session = Depends(get_db), person: Person = Depends(get_coordinator)):
    """The coordinator decided. It can be the suggestion or an own choice.
    If anything changed since the coordinator looked, nobody is sent."""
    operation = person.operation
    with changes(db):
        suggested = {(step['team'].id, step['zone'].id) for step in plan_of(db, operation)[0]}
        for order in form.orders:
            team, zone = find(db, Team, order.team_id, operation), find(db, Zone, order.zone_id, operation)
            if zone.status != zones.WAITING:
                raise HTTPException(409, f'Zone {zone.number} was closed a moment ago, so nobody was sent. Look at the new plan.')
            if team.zone_id != order.from_zone_id:
                raise HTTPException(409, f'{team.name} got another job a moment ago, so nobody was sent. Look at the new plan.')
            if not team.is_ready:
                raise HTTPException(409, f'{team.name} is not ready for a new job yet, so nobody was sent.')
            if team.lat is None:
                raise HTTPException(409, f'We do not know where {team.name} is, so nobody was sent.')
            send(db, operation, team, zone, by=person.name, was_suggested=(team.id, zone.id) in suggested)
    return {'message': 'Sent'}


@command_router.get('/api/zone/{zone_id}/teams')
def get_choices(zone_id: int, db: Session = Depends(get_db), person: Person = Depends(get_coordinator)):
    """Every team that could go to this zone, nearest first, so the coordinator can choose another one."""
    zone = find(db, Zone, zone_id, person.operation)
    choices = [{'team_id': team.id, 'from_zone_id': team.zone_id, 'way': zones.way(team, zone)}
               for team in teams_that_can_go(db, person.operation) if team.zone_id != zone.id]
    return {'teams': sorted(choices, key=lambda choice: choice['way']['metres'])}


@command_router.post('/api/zone/{zone_id}/correct')
def correct_zone(zone_id: int, seen: Correction, db: Session = Depends(get_db), person: Person = Depends(get_coordinator)):
    """The coordinator looked at the photo and the AI was wrong."""
    if not 0 <= seen.people <= MOST_PEOPLE:
        raise HTTPException(400, f'The number of people must be 0 to {MOST_PEOPLE}.')
    with changes(db):
        zone = find(db, Zone, zone_id, person.operation)
        if zone.status != zones.WAITING:
            raise HTTPException(409, f'Zone {zone.number} was closed a moment ago, so nothing was changed.')
        before = _seen_text(zone)
        zones.correct(zone, seen.people, seen.damage, by=person.name)
        log(db, person.operation, f'{person.name} corrected zone {zone.number}: {_seen_text(zone)}. Before: {before}.')
    return zones.zone_as_json(zone, zones.reports_of(db, zone.id))


def _seen_text(zone):
    damage = zone.severity_label if zone.severity_label in ('moderate', 'severe') else 'no'
    return f'{people(zone.victim_count)}, {damage} damage'


@command_router.patch('/api/zone/{zone_id}')
def change_zone(zone_id: int, change: ZoneChange, db: Session = Depends(get_db), person: Person = Depends(get_coordinator)):
    """The coordinator says: everyone is saved, false alarm, or put it back on the list."""
    with changes(db):
        zone = find(db, Zone, zone_id, person.operation)
        if change.status == zone.status:
            pass        # pressed twice; do not count the same people twice
        elif change.status == zones.WAITING:
            zones.put_back(zone)
            log(db, person.operation, f'{person.name} put zone {zone.number} back on the list.')
        else:
            if zone.status != zones.WAITING:
                zones.put_back(zone)
            is_rescue = change.status == zones.RESCUED
            zones.close(zone, change.status, saved=zone.victim_count if is_rescue else 0)
            free_teams_at(db, zone)
            log(db, person.operation, f'{person.name} marked zone {zone.number} as {"saved" if is_rescue else "a false alarm"}.')
    return zones.zone_as_json(zone, zones.reports_of(db, zone.id))


# ---------- Teams ----------

@command_router.put('/api/pass-key')
def change_pass_key(form: NewPassKey, request: Request, db: Session = Depends(get_db),
                    person: Person = Depends(get_coordinator)):
    """For when a stranger has the key. Teams that already joined stay in."""
    with changes(db):
        person.operation.pass_key = check_new_pass_key(db, request, form.pass_key)
        log(db, person.operation, f'{person.name} changed the pass key.')
    return {'message': 'Saved'}


@command_router.post('/api/teams')
def add_team(form: NewTeam, db: Session = Depends(get_db), person: Person = Depends(get_coordinator)):
    """For a team that has no phone with the app. The coordinator calls it."""
    name = check_team(form.name, form.carries)
    check_position(form)
    with changes(db):
        if find_by_name(db, person.operation, name):
            raise HTTPException(400, f'There is already a team called {name}.')
        team = Team(operation_id=person.operation.id, name=name, carries=form.carries, lat=form.lat, long=form.long)
        db.add(team)
        log(db, person.operation, f'{person.name} added the team {name}.')
    return team_as_json(team)


@command_router.post('/api/team/{team_id}/call-back')
def call_team_back(team_id: int, db: Session = Depends(get_db), person: Person = Depends(get_coordinator)):
    with changes(db):
        team = find(db, Team, team_id, person.operation)
        set_free(team)
        log(db, person.operation, f'{person.name} called {team.name} back.')
    return team_as_json(team)


@command_router.post('/api/team/{team_id}/ready')
def team_is_ready(team_id: int, db: Session = Depends(get_db), person: Person = Depends(get_coordinator)):
    """For a team that does not use the app and said this by phone."""
    with changes(db):
        team = find(db, Team, team_id, person.operation)
        team.is_ready = True
        log(db, person.operation, f'{team.name} is ready for a new job.')
    return team_as_json(team)


@command_router.patch('/api/team/{team_id}')
def move_team(team_id: int, position: Position, db: Session = Depends(get_db), person: Person = Depends(get_coordinator)):
    """The team is somewhere else now."""
    check_position(position)
    with changes(db):
        team = find(db, Team, team_id, person.operation)
        team.lat, team.long = position.lat, position.long
    return team_as_json(team)


@command_router.delete('/api/team/{team_id}')
def remove_team(team_id: int, db: Session = Depends(get_db), person: Person = Depends(get_coordinator)):
    with changes(db):
        team = find(db, Team, team_id, person.operation)
        if team.zone_id:
            raise HTTPException(409, f'{team.name} has a job now. Call the team back first.')
        # Sign its phones out. The database can give the same id to a new team, so nobody may keep the old one.
        db.query(LoginSession).filter(LoginSession.team_id == team.id).update({'is_active': False, 'team_id': None})
        log(db, person.operation, f'{person.name} removed the team {team.name}.')
        db.delete(team)
    return {'message': 'Team removed'}
