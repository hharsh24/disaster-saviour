"""Everything a rescue team can do: join with the pass key, see its job, and say who was saved."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

import zones
from auth import Person, find_operation, get_team_member, start_session
from database import get_db
from ml.photo import is_real_place
from models_db import Team, Zone
from rescue import changes, free_teams_at, log, people, set_free

MOST_PEOPLE = 10_000        # a higher number is a typing mistake

teams_router = APIRouter()


class PassKey(BaseModel):
    pass_key: str


class JoinForm(PassKey):
    name: str
    carries: int
    is_our_team: bool = False       # True: a team with this name exists, and this phone belongs to it


class Position(BaseModel):
    lat: float
    long: float


class JobResult(BaseModel):
    zone_id: int                    # the job this person saw on the screen
    result: Literal['saved', 'false_alarm']     # false_alarm: nobody needs help here
    saved: int = 0                  # how many people this team saved
    people_left: int = 0            # how many people there still need help


def team_as_json(team):
    return {
        'id': team.id,
        'name': team.name,
        'carries': team.carries,
        'lat': team.lat,
        'long': team.long,
        'zone_id': team.zone_id,
        'is_ready': team.is_ready,
        'sent_by': team.sent_by,
        'sent_at': zones.time_as_json(team.sent_at),
    }


def check_team(name, carries):
    name = name.strip()
    if not 1 <= len(name) <= 30:
        raise HTTPException(400, 'Give the team a name of 1 to 30 characters.')
    if not 1 <= carries <= 500:
        raise HTTPException(400, 'The number of people a team can carry must be 1 to 500.')
    return name


def check_position(position):
    if not is_real_place(position.lat, position.long):
        raise HTTPException(400, 'That position is not on Earth. Latitude is -90 to 90 and longitude is -180 to 180.')


def find_by_name(db, operation, name):
    return db.query(Team).filter(Team.operation_id == operation.id, func.lower(Team.name) == name.lower()).first()


# ---------- Join ----------

@teams_router.post('/api/check-pass-key')
def check_pass_key(form: PassKey, request: Request, db: Session = Depends(get_db)):
    """The first step for a team. Tells early if the key is wrong."""
    find_operation(db, request, form.pass_key)
    return {'message': 'The pass key is right'}


@teams_router.post('/api/join')
def join(form: JoinForm, request: Request, db: Session = Depends(get_db)):
    """The second step: the team gives its name, and this phone is signed in as that team."""
    name = check_team(form.name, form.carries)
    with changes(db):
        operation = find_operation(db, request, form.pass_key)
        team = find_by_name(db, operation, name)
        if team and not form.is_our_team:
            raise HTTPException(409, f'There is already a team called {team.name}.')
        if not team:
            team = Team(operation_id=operation.id, name=name, carries=form.carries)
            db.add(team)
            log(db, operation, f'{name} joined.')
    return start_session(db, request, Person(team.name, operation, team))


# ---------- The job ----------

@teams_router.get('/api/my-team')
def get_my_team(db: Session = Depends(get_db), person: Person = Depends(get_team_member)):
    """My team and its job."""
    team = person.team
    zone = db.get(Zone, team.zone_id) if team.zone_id else None
    others = db.query(Team).filter(Team.zone_id == zone.id, Team.id != team.id).order_by(Team.name) if zone else []
    # A new team has to show where it is. Without internet, these pins are all it can see on the map.
    around = zones.waiting_zones(db, person.operation) if team.lat is None else []
    return {
        'team': team_as_json(team),
        'job': zones.zone_as_json(zone, zones.reports_of(db, zone.id)) if zone else None,
        'way': zones.way(team, zone) if zone else None,
        'other_teams': [other.name for other in others],
        'zones': [zones.zone_as_json(other, []) for other in around],
    }


@teams_router.post('/api/my-team/position')
def update_my_position(position: Position, db: Session = Depends(get_db), person: Person = Depends(get_team_member)):
    check_position(position)
    with changes(db):
        person.team.lat, person.team.long = position.lat, position.long
    return team_as_json(person.team)


@teams_router.post('/api/my-team/finish')
def finish_job(answer: JobResult, db: Session = Depends(get_db), person: Person = Depends(get_team_member)):
    """The team is there and can see, so its numbers replace the numbers from the photo."""
    if not 0 <= answer.saved <= MOST_PEOPLE or not 0 <= answer.people_left <= MOST_PEOPLE:
        raise HTTPException(400, f'The number of people must be 0 to {MOST_PEOPLE}.')
    team, operation = person.team, person.operation
    with changes(db):
        if team.zone_id != answer.zone_id:
            raise HTTPException(409, 'Your job has changed. Look at the new one.')
        zone = db.get(Zone, answer.zone_id)
        if answer.result == 'saved':
            _count_saved_people(zone, answer)
            # The team is full now. It gets no new job until it says that it is ready.
            set_free(team, standing_at=zone, is_ready=False)
            left = answer.people_left
            rest = f'{people(left)} {"is" if left == 1 else "are"} still there.' if left else 'Nobody is left there.'
            log(db, operation, f'{team.name} saved {people(answer.saved)} at zone {zone.number}. {rest}')
        else:
            set_free(team, standing_at=zone)
            if zone.status == zones.WAITING:
                # If people were saved here before, it was not a false alarm. They are just all gone now.
                zones.close(zone, zones.RESCUED if zone.saved_count else zones.FALSE_ALARM)
                free_teams_at(db, zone)
                log(db, operation, f'{team.name} says nobody needs help at zone {zone.number}.')
    return team_as_json(team)


def _count_saved_people(zone, answer):
    """Two teams can work at one place. When the first one says "nobody is left", the place is closed,
    but the second one keeps its job until it has said how many people it saved."""
    zone.saved_count += answer.saved
    zone.corrected_by = None        # the team on the spot knows better than anyone looking at a photo
    if answer.people_left:
        zone.status, zone.victim_count, zone.saved_at_closing = zones.WAITING, answer.people_left, 0
    else:
        zone.status = zones.RESCUED
        zone.saved_at_closing += answer.saved


@teams_router.post('/api/my-team/ready')
def my_team_is_ready(db: Session = Depends(get_db), person: Person = Depends(get_team_member)):
    with changes(db):
        person.team.is_ready = True
        log(db, person.operation, f'{person.team.name} is ready for a new job.')
    return team_as_json(person.team)
