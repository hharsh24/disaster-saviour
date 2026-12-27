"""Disaster Saviour: the web server. Pages come first, then the API the pages use."""
import os
import socket
import sys
import threading
import uuid
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

import zones
from auth import Person, auth_router, get_person, signed_in_person
from command import command_router
from database import get_db, new_pass_key, prepare_database
from ml import inference
from ml.photo import is_real_place, open_photo
from ml.scoring import DAMAGE_LEVEL, worst_damage
from models_db import Report, Zone
from rescue import changes, find, log
from settings import BASE_DIR, HTTPS_ONLY, PHOTOS_DIR, SECRET_KEY
from teams import teams_router

MAX_PHOTO_MB = 40
LOG_TEXT = {
    'added': '{name} added a photo of a new place: zone {zone}.',
    'updated': '{name} added another photo of zone {zone}.',
    'reopened': '{name} added a photo that shows something at zone {zone}. It is back on the list.',
    'still_closed': '{name} added a photo of zone {zone}. Nothing is seen there, so it stays closed.',
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    prepare_database()
    # Load the AI in the background, so the pages open at once.
    threading.Thread(target=inference.load_models, daemon=True).start()
    yield


app = FastAPI(title='Disaster Saviour', lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=SECRET_KEY, same_site='lax', https_only=HTTPS_ONLY)
app.include_router(auth_router)
app.include_router(command_router)
app.include_router(teams_router)
app.mount('/static', StaticFiles(directory=BASE_DIR / 'static'), name='static')
templates = Jinja2Templates(directory=BASE_DIR / 'templates')


@app.middleware('http')
async def add_safety_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'      # do not guess file types
    response.headers['X-Frame-Options'] = 'DENY'                # nobody can hide our page inside theirs
    response.headers.setdefault('Cache-Control', 'no-cache')    # always check for a newer version
    return response


# ---------- Pages ----------

# The first page has two doors: coordinator and team.
@app.get('/')
def start_page(request: Request, person: Person = Depends(signed_in_person)):
    return show_door(request, person, 'start.html')


@app.get('/coordinator')
def coordinator_door(request: Request, person: Person = Depends(signed_in_person)):
    return show_door(request, person, 'coordinator.html', suggested_key=new_pass_key())


@app.get('/team')
def team_door(request: Request, person: Person = Depends(signed_in_person)):
    return show_door(request, person, 'team.html')


@app.get('/command')
def command_page(request: Request, person: Person = Depends(signed_in_person)):
    return show_page(request, person, 'command.html', for_coordinator=True, address=address_for_teams(request))


@app.get('/zones')
def zones_page(request: Request, person: Person = Depends(signed_in_person)):
    return show_page(request, person, 'zones.html', for_coordinator=True)


@app.get('/teams')
def teams_page(request: Request, person: Person = Depends(signed_in_person)):
    return show_page(request, person, 'teams.html', for_coordinator=True, address=address_for_teams(request))


@app.get('/my-team')
def my_team_page(request: Request, person: Person = Depends(signed_in_person)):
    return show_page(request, person, 'my_team.html', for_coordinator=False)


@app.get('/upload')
def upload_page(request: Request, person: Person = Depends(signed_in_person)):
    return show_page(request, person, 'upload.html')


def show_door(request, person, template, **values):
    """A page for people who are not signed in yet."""
    if person:
        return RedirectResponse(person.first_page)
    return templates.TemplateResponse(request, template, values)


def show_page(request, person, template, for_coordinator=None, **values):
    """A page for signed-in people. If it is for the other role, they go to their own page."""
    if not person:
        return RedirectResponse('/')
    if for_coordinator is not None and for_coordinator != person.is_coordinator:
        return RedirectResponse(person.first_page)
    return templates.TemplateResponse(request, template, {'person': person, **values})


def address_for_teams(request):
    """What teams open on their phones. None if only this computer can open the app."""
    if request.url.hostname not in ('localhost', '127.0.0.1'):
        return str(request.base_url)
    if os.environ.get('HOST') != '0.0.0.0':
        return None
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(('10.255.255.255', 1))        # sends nothing; it only finds our own address
            return f'http://{probe.getsockname()[0]}:{request.url.port}/'
        except OSError:
            return None                                 # no Wi-Fi or hotspot


# ---------- API ----------

@app.get('/health')
@app.head('/health')
def health():
    """Is the server running, and can the AI check photos?"""
    return {'status': 'ok', 'ai': inference.ai_status()}


# This is "def" and not "async def" on purpose. FastAPI then runs it in its own thread,
# so the site keeps working for everybody else while the AI looks at a photo.
@app.post('/api/detect')
def check_photo(
    file: UploadFile = File(None),
    lat: float = Form(None),
    long: float = Form(None),
    db: Session = Depends(get_db),
    person: Person = Depends(get_person),
):
    """Check one photo and add its place to the list."""
    if file is None:
        raise HTTPException(400, 'Choose a photo first.')
    photo_bytes = file.file.read(MAX_PHOTO_MB * 1024 * 1024 + 1)
    if len(photo_bytes) > MAX_PHOTO_MB * 1024 * 1024:
        raise HTTPException(413, f'This photo is too big. The limit is {MAX_PHOTO_MB} MB.')
    try:
        image, gps = open_photo(photo_bytes)
    except ValueError:
        raise HTTPException(400, 'This file could not be opened as a photo. Use a JPG, PNG or WEBP photo.')

    # The photo's own GPS is better than a click on a map. Never guess a place.
    if gps:
        lat, long = gps
    elif lat is None or long is None:
        raise HTTPException(400, 'This photo has no GPS position. Mark on the map where it was taken.')
    elif not is_real_place(lat, long):
        raise HTTPException(400, 'That position is not on Earth. Latitude is -90 to 90 and longitude is -180 to 180.')

    try:
        found = inference.look_at_photo(image)
    except inference.AiNotReady:
        raise HTTPException(503, 'The AI is not working, so this photo was NOT checked and nothing was saved. '
                                 'Look at the photo yourself, or try again.')
    people = len(found['people'])
    damage = worst_damage(DAMAGE_LEVEL.get(thing['name']) for thing in found['damage'])

    photo_name = f'{uuid.uuid4().hex}.jpg'
    image.save(PHOTOS_DIR / photo_name, 'JPEG', quality=88)
    try:
        with changes(db):
            zone, report, what_happened = zones.add_report(
                db, person.operation, lat, long, people, damage, photo=photo_name, found=found, added_by=person.name)
            log(db, person.operation, LOG_TEXT[what_happened].format(name=person.name, zone=zone.number))
    except Exception:
        (PHOTOS_DIR / photo_name).unlink(missing_ok=True)       # do not leave a photo without a report
        raise
    return {
        'what_happened': what_happened,
        'place_from': 'photo' if gps else 'map',
        'zone': zones.zone_as_json(zone, zones.reports_of(db, zone.id)),
        'report': zones.report_as_json(report),
    }


@app.get('/api/zone/{zone_id}/photos')
def get_zone_photos(zone_id: int, db: Session = Depends(get_db), person: Person = Depends(get_person)):
    """Every photo of one place, newest first."""
    zone = find(db, Zone, zone_id, person.operation)
    return {'photos': [zones.report_as_json(report) for report in reversed(zones.reports_of(db, zone.id))]}


@app.get('/api/photo/{report_id}')
def get_photo(report_id: int, db: Session = Depends(get_db), person: Person = Depends(get_person)):
    report = db.query(Report).join(Zone, Zone.id == Report.zone_id).filter(
        Report.id == report_id, Zone.operation_id == person.operation.id).first()
    if not report or not (PHOTOS_DIR / report.photo).exists():
        raise HTTPException(404, 'That photo does not exist.')
    return FileResponse(PHOTOS_DIR / report.photo, media_type='image/jpeg')


if __name__ == '__main__':
    import uvicorn
    # Normally only this computer can open the app. With --share, phones on the same Wi-Fi or hotspot can too.
    if '--share' in sys.argv:
        os.environ['HOST'] = '0.0.0.0'
    uvicorn.run('main:app', host=os.environ.get('HOST', '127.0.0.1'), port=int(os.environ.get('PORT', 8000)))
