"""What happens when a team is sent, a place is closed or people are saved.

Nothing here happens by itself. Every function runs because a coordinator or a team pressed a button.
"""
import threading
from contextlib import contextmanager

from fastapi import HTTPException
from sqlalchemy.orm import Session

import zones
from models_db import Event, Team, now
from plan import make_plan

_one_at_a_time = threading.Lock()


@contextmanager
def changes(db: Session):
    """Use this around every change: `with changes(db):`

    Only one change happens at a time, and it starts with fresh data. So two people cannot send
    one team to two places, and no team goes to a place that was closed a moment ago.
    If something goes wrong inside, nothing is saved.
    """
    with _one_at_a_time:
        db.rollback()       # forget what we read before we had our turn
        yield
        db.commit()


def find(db: Session, kind, thing_id, operation):
    """A team or zone of this operation. Those of other operations look as if they do not exist."""
    thing = db.get(kind, thing_id)
    if not thing or thing.operation_id != operation.id:
        raise HTTPException(404, f'That {kind.__name__.lower()} does not exist any more.')
    return thing


def log(db: Session, operation, text):
    db.add(Event(operation_id=operation.id, text=text))


def people(count):
    return '1 person' if count == 1 else f'{count} people'


def teams_of(db: Session, operation):
    return db.query(Team).filter(Team.operation_id == operation.id).order_by(Team.name).all()


def teams_that_can_go(db: Session, operation):
    """Teams that are ready, and we know where they are. Some of them may have a job now."""
    return [team for team in teams_of(db, operation) if team.is_ready and team.lat is not None]


def plan_of(db: Session, operation):
    """What the app suggests at this moment: (steps, still_waiting). It is never saved, so it is never out of date."""
    return make_plan(zones.waiting_zones(db, operation), teams_that_can_go(db, operation))


def send(db: Session, operation, team, zone, by, was_suggested):
    team.zone_id, team.sent_by, team.sent_at = zone.id, by, now()
    own_choice = '' if was_suggested else ' This was an own choice, not the suggestion.'
    log(db, operation, f'{team.name} was sent to zone {zone.number} by {by}.{own_choice}')


def set_free(team, standing_at=None, is_ready=True):
    """The team has no job any more. standing_at: the zone where it is, if it worked there."""
    team.zone_id = team.sent_by = team.sent_at = None
    team.is_ready = is_ready
    if standing_at:
        team.lat, team.long = standing_at.lat, standing_at.long


def free_teams_at(db: Session, zone):
    """The place is closed, so nobody has a job there any more."""
    for team in db.query(Team).filter(Team.zone_id == zone.id):
        set_free(team, standing_at=zone if zone.status == zones.RESCUED else None)
