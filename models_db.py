"""The database tables. Everything belongs to one operation: one coordinator and their teams."""
import datetime

from sqlalchemy import JSON, Boolean, Column, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint

from database import Base


def now():
    """The time in UTC. The browser changes it to local time."""
    return datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)


class Operation(Base):
    """One rescue: a coordinator, their teams, and the places. Operations cannot see each other."""
    __tablename__ = 'operations'

    id = Column(Integer, primary_key=True)
    pass_key = Column(String, unique=True, nullable=False)  # teams join with this; the coordinator can read it
    created_at = Column(DateTime, default=now)


class User(Base):
    """A coordinator. Teams have no account; they join with the pass key."""
    __tablename__ = 'users'

    id = Column(Integer, primary_key=True)
    username = Column(String, unique=True, index=True)
    hashed_password = Column(String)
    operation_id = Column(Integer, ForeignKey('operations.id'))


class Zone(Base):
    """One place. Several photos can show the same place.

    The score is not saved here. It is worked out from people and damage each time,
    so it can never be out of date.
    """
    __tablename__ = 'zones'

    id = Column(Integer, primary_key=True)
    operation_id = Column(Integer, ForeignKey('operations.id'), index=True)
    number = Column(Integer)                                # what people see: 1, 2, 3 in each operation
    lat = Column(Float, nullable=False)
    long = Column(Float, nullable=False)
    victim_count = Column(Integer, default=0)               # people who still need help
    severity_label = Column(String, default='none')         # none, moderate or severe
    corrected_by = Column(String)                           # the coordinator who corrected the AI's numbers
    status = Column(String, default='pending')              # pending, rescued or false_alarm
    saved_count = Column(Integer, default=0)                # people saved here so far
    saved_at_closing = Column(Integer, default=0)           # how many of them were added when it was closed
    timestamp = Column(DateTime, default=now)


class Report(Base):
    """One photo of a place, and what the AI saw in it. These are never changed or deleted."""
    __tablename__ = 'reports'

    id = Column(Integer, primary_key=True)
    zone_id = Column(Integer, ForeignKey('zones.id'), index=True, nullable=False)
    photo = Column(String, nullable=False)                  # file name in the photos folder
    victim_count = Column(Integer, nullable=False)
    severity_label = Column(String, nullable=False)
    found = Column(JSON, nullable=False)                    # every box the AI drew
    added_by = Column(String)
    timestamp = Column(DateTime, default=now)


class Team(Base):
    """A rescue team. It is free when zone_id is empty and it is ready."""
    __tablename__ = 'teams'
    __table_args__ = (UniqueConstraint('operation_id', 'name'),)

    id = Column(Integer, primary_key=True)
    operation_id = Column(Integer, ForeignKey('operations.id'), index=True, nullable=False)
    name = Column(String, nullable=False)
    carries = Column(Integer, nullable=False)               # how many people it can save in one trip
    lat = Column(Float)                                     # empty until the team says where it is
    long = Column(Float)
    zone_id = Column(Integer, ForeignKey('zones.id'), index=True)
    is_ready = Column(Boolean, nullable=False, default=True)        # False while it takes people to a safe place
    sent_by = Column(String)
    sent_at = Column(DateTime)


class Event(Base):
    """One line in the log: what happened, and when."""
    __tablename__ = 'events'

    id = Column(Integer, primary_key=True)
    operation_id = Column(Integer, ForeignKey('operations.id'), index=True, nullable=False)
    text = Column(String, nullable=False)
    timestamp = Column(DateTime, default=now)


class LoginSession(Base):
    """One browser that is signed in: a coordinator (username) or a team (team_id)."""
    __tablename__ = 'login_sessions'

    id = Column(Integer, primary_key=True)
    token = Column(String, index=True)                      # random; the browser's cookie holds the same one
    operation_id = Column(Integer, ForeignKey('operations.id'))
    username = Column(String, index=True)
    team_id = Column(Integer, ForeignKey('teams.id'), index=True)
    login_time = Column(DateTime, default=now)
    last_seen = Column(DateTime, default=now)
    is_active = Column(Boolean, default=True)
