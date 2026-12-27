"""Who is using the app: a coordinator with a password, or a team that joined with the pass key."""
import datetime
import re
import secrets
import time
from dataclasses import dataclass
from typing import Optional

import bcrypt
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from database import get_db
from models_db import LoginSession, Operation, Team, User, now
from rescue import changes, log

MAX_WRONG_TRIES = 5
WAIT_SECONDS = 5 * 60

auth_router = APIRouter()


class SignInForm(BaseModel):
    username: str
    password: str


class StartForm(SignInForm):
    pass_key: str


@dataclass
class Person:
    """Who sent this request."""
    name: str
    operation: Operation
    team: Optional[Team] = None     # empty for a coordinator

    @property
    def is_coordinator(self):
        return self.team is None

    @property
    def first_page(self):
        return '/command' if self.is_coordinator else '/my-team'


# ---------- Passwords ----------

def hash_password(password):
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def password_is_right(password, hashed):
    password = password.encode()
    return len(password) <= 72 and bcrypt.checkpw(password, hashed.encode())    # 72 is bcrypt's limit


def find_user(db, username):
    return db.query(User).filter(func.lower(User.username) == username.strip().lower()).first()


# ---------- Stop password guessing ----------

_wrong_tries = {}       # (computer, what) -> times of recent wrong tries


def check_not_blocked(key):
    recent = [moment for moment in _wrong_tries.get(key, []) if time.time() - moment < WAIT_SECONDS]
    _wrong_tries[key] = recent
    if not recent:
        del _wrong_tries[key]
    if len(recent) >= MAX_WRONG_TRIES:
        raise HTTPException(429, 'Too many wrong tries. Wait 5 minutes, then try again.')


def remember_wrong_try(key):
    _wrong_tries.setdefault(key, []).append(time.time())


# ---------- Pass keys ----------

def clean_pass_key(pass_key):
    """Teams hear the key on the phone or radio, so capital letters and spaces around it do not matter."""
    return pass_key.strip().lower()


def find_operation(db, request, pass_key):
    """The operation with this pass key. Guessing is limited, like for passwords."""
    key = (request.client.host, 'pass key')
    check_not_blocked(key)
    operation = db.query(Operation).filter(Operation.pass_key == clean_pass_key(pass_key)).first()
    if not operation:
        remember_wrong_try(key)
        raise HTTPException(400, 'That pass key is not right. Ask your coordinator.')
    return operation


def check_new_pass_key(db, request, pass_key):
    """A pass key that a coordinator may use."""
    key = (request.client.host, 'pass key')
    check_not_blocked(key)
    pass_key = clean_pass_key(pass_key)
    if not 6 <= len(pass_key) <= 30:
        raise HTTPException(400, 'The pass key must have 6 to 30 characters.')
    if db.query(Operation).filter(Operation.pass_key == pass_key).first():
        remember_wrong_try(key)     # this answer tells that the key exists, so it counts as a guess
        raise HTTPException(400, 'Choose a different pass key.')
    return pass_key


# ---------- Who is signed in ----------

def signed_in_person(request: Request, db: Session = Depends(get_db)):
    """The person, or None. Checks the database too, so signing out really ends the session."""
    session = _find_session(request, db)
    if not session or not session.is_active:
        return None
    operation = db.get(Operation, session.operation_id)
    if session.team_id:
        team = db.get(Team, session.team_id)
        person = Person(team.name, operation, team) if team else None
    else:
        user = find_user(db, session.username)
        person = Person(user.username, operation) if user else None
    if person and now() - session.last_seen > datetime.timedelta(seconds=30):
        session.last_seen = now()
        db.commit()
    return person


def get_person(person: Person = Depends(signed_in_person)):
    if not person:
        raise HTTPException(401, 'Sign in first.')
    return person


def get_coordinator(person: Person = Depends(get_person)):
    """Use this on every API address that only a coordinator may use."""
    if not person.is_coordinator:
        raise HTTPException(403, 'Only the coordinator can do this.')
    return person


def get_team_member(person: Person = Depends(get_person)):
    """Use this on every API address that only a rescue team may use."""
    if person.is_coordinator:
        raise HTTPException(403, 'Only a rescue team can do this.')
    return person


def start_session(db, request, person):
    session = LoginSession(
        token=secrets.token_urlsafe(32), operation_id=person.operation.id,
        username=person.name if person.is_coordinator else None,
        team_id=None if person.is_coordinator else person.team.id)
    db.add(session)
    db.commit()
    request.session.clear()
    request.session['token'] = session.token
    return {'first_page': person.first_page}


def _find_session(request, db):
    token = request.session.get('token')
    return db.query(LoginSession).filter(LoginSession.token == token).first() if token else None


# ---------- API ----------

@auth_router.post('/api/start')
def start_operation(form: StartForm, request: Request, db: Session = Depends(get_db)):
    """A new coordinator starts a new operation with a new pass key."""
    username = form.username.strip()
    if not re.fullmatch(r'[A-Za-z0-9._-]{3,30}', username):
        raise HTTPException(400, 'Your name must be 3 to 30 letters, numbers, dots, dashes or underscores.')
    if len(form.password) < 8:
        raise HTTPException(400, 'Your password must have at least 8 characters.')
    if len(form.password.encode()) > 72:
        raise HTTPException(400, 'Your password is too long. Use 72 characters or fewer.')
    if form.password.lower() == username.lower():
        raise HTTPException(400, 'Your password must be different from your name.')
    if clean_pass_key(form.password) == clean_pass_key(form.pass_key):
        raise HTTPException(400, 'Your password must be different from the pass key, because your teams know the pass key.')
    hashed_password = hash_password(form.password)      # slow on purpose, so do it before our turn starts
    with changes(db):
        pass_key = check_new_pass_key(db, request, form.pass_key)
        if find_user(db, username):
            raise HTTPException(400, 'That name is taken. Choose another one, or sign in.')
        operation = Operation(pass_key=pass_key)
        db.add(operation)
        db.flush()      # gives the operation its number
        db.add(User(username=username, hashed_password=hashed_password, operation_id=operation.id))
        log(db, operation, f'{username} started this rescue.')
    return start_session(db, request, Person(username, operation))


@auth_router.post('/api/login')
def login(form: SignInForm, request: Request, db: Session = Depends(get_db)):
    """A coordinator comes back."""
    key = (request.client.host, form.username.strip().lower())
    check_not_blocked(key)
    user = find_user(db, form.username)
    # Older versions made an account admin/admin that everybody can guess. Never accept it.
    is_old_default = form.password == 'admin'
    if not user or is_old_default or not password_is_right(form.password, user.hashed_password):
        remember_wrong_try(key)
        raise HTTPException(400, 'That name or password is not right.')
    return start_session(db, request, Person(user.username, db.get(Operation, user.operation_id)))


@auth_router.post('/api/logout')
def logout(request: Request, db: Session = Depends(get_db)):
    session = _find_session(request, db)
    if session:
        session.is_active = False
        db.commit()
    request.session.clear()
    return {'message': 'Signed out'}
