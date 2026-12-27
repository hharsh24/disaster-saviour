"""Rules for places: which photos belong together, and what a new photo changes.

The main rule: a new photo can make a place MORE urgent by itself, but only a person
can make it less urgent. The AI misses people, so "nobody seen" must not erase them.
A person can always correct the AI, up or down.
"""
import math

from sqlalchemy.orm import Session

from ml.scoring import damage_points, level, people_points, score, worst_damage
from models_db import Report, Zone

WAITING, RESCUED, FALSE_ALARM = 'pending', 'rescued', 'false_alarm'
# GPS can be wrong by 5 to 10 metres, so two photos this close show the same place.
SAME_PLACE_METRES = 25
COMPASS = ('north', 'north-east', 'east', 'south-east', 'south', 'south-west', 'west', 'north-west')


def metres_between(lat1, long1, lat2, long2):
    """Distance between two points. Good enough for short distances."""
    north = (lat2 - lat1) * 111_320
    east = (long2 - long1) * 111_320 * math.cos(math.radians(lat1))
    return math.hypot(north, east)


def way(start, end):
    """How far and in which direction. It needs no map and no internet."""
    north = end.lat - start.lat
    east = (end.long - start.long) * math.cos(math.radians(start.lat))
    angle = math.degrees(math.atan2(east, north)) % 360
    return {'metres': round(metres_between(start.lat, start.long, end.lat, end.long)),
            'direction': COMPASS[round(angle / 45) % 8]}


def zones_of(db: Session, operation):
    return db.query(Zone).filter(Zone.operation_id == operation.id)


def nearest_zone(db: Session, operation, lat, long):
    """The closest zone within SAME_PLACE_METRES, or None."""
    close = [(metres_between(lat, long, zone.lat, zone.long), zone) for zone in zones_of(db, operation)]
    close = [pair for pair in close if pair[0] <= SAME_PLACE_METRES]
    return min(close, key=lambda pair: pair[0])[1] if close else None


def add_report(db: Session, operation, lat, long, people, damage, **report_details):
    """Add one checked photo. Returns (zone, report, what_happened)."""
    zone = nearest_zone(db, operation, lat, long)
    if zone is None:
        last = max((number for number, in zones_of(db, operation).with_entities(Zone.number)), default=0)
        zone = Zone(operation_id=operation.id, number=last + 1, lat=lat, long=long,
                    victim_count=people, severity_label=damage, status=WAITING)
        db.add(zone)
        what_happened = 'added'
    elif zone.status == WAITING:
        # Keep the higher count. Adding them up could count the same person twice.
        zone.victim_count = max(zone.victim_count, people)
        zone.severity_label = worst_damage([zone.severity_label, damage])
        what_happened = 'updated'
    elif people > 0 or damage != 'none':
        # A team closed this place, but something is there now. Put it back on the list.
        zone.status, zone.victim_count, zone.severity_label = WAITING, people, damage
        zone.saved_at_closing = 0       # the people saved before stay saved
        what_happened = 'reopened'
    else:
        what_happened = 'still_closed'

    zone.corrected_by = None        # the correction was about older photos
    db.flush()      # gives a new zone its number
    report = Report(zone_id=zone.id, victim_count=people, severity_label=damage, **report_details)
    db.add(report)
    db.flush()
    return zone, report, what_happened


def correct(zone, people, damage, by):
    """A person looked at the photo. What they see counts more than what the AI saw."""
    zone.victim_count, zone.severity_label, zone.corrected_by = people, damage, by


def close(zone, status, saved=0):
    """The place needs no more help. saved: people who were saved and not counted yet."""
    zone.status = status
    zone.saved_count += saved
    zone.saved_at_closing = saved


def put_back(zone):
    """It was closed by mistake, so the people counted at closing were not saved."""
    zone.status = WAITING
    zone.saved_count -= zone.saved_at_closing
    zone.saved_at_closing = 0


def points_of(zone):
    return score(zone.victim_count, zone.severity_label)


def points_as_json(people, damage):
    """The score and the two numbers it is made of, so the page can show the reason."""
    return {
        'people': round(people_points(people), 1),
        'damage': damage_points(damage),
        'total': round(score(people, damage), 1),
    }


def waiting_zones(db: Session, operation):
    """Zones that need help, most urgent first. If two are equal, the older one is first."""
    waiting = zones_of(db, operation).filter(Zone.status == WAITING).order_by(Zone.id)
    return sorted(waiting, key=points_of, reverse=True)


def reports_by_zone(db: Session, operation):
    """{zone id: its photos, oldest first}. Reads only the people count, to stay fast."""
    reports = {}
    ours = db.query(Report.zone_id, Report.victim_count).join(Zone, Zone.id == Report.zone_id)
    for report in ours.filter(Zone.operation_id == operation.id).order_by(Report.id):
        reports.setdefault(report.zone_id, []).append(report)
    return reports


def reports_of(db: Session, zone_id):
    """Every photo of one zone, oldest first."""
    return db.query(Report).filter(Report.zone_id == zone_id).order_by(Report.id).all()


def zone_as_json(zone, reports):
    """What the web page needs to know about one zone. reports: oldest first."""
    points = points_of(zone)
    return {
        'id': zone.id,
        'number': zone.number,
        'lat': zone.lat,
        'long': zone.long,
        'people': zone.victim_count,
        'saved': zone.saved_count,
        'damage': worst_damage([zone.severity_label]),
        'points': points_as_json(zone.victim_count, zone.severity_label),
        'level': level(points),
        'status': zone.status,
        'corrected_by': zone.corrected_by,
        'first_seen': time_as_json(zone.timestamp),
        'photos': len(reports),
        'newest_photo_people': reports[-1].victim_count if reports else None,
    }


def report_as_json(report):
    return {
        'id': report.id,
        'photo': f'/api/photo/{report.id}',
        'people': report.victim_count,
        'found': report.found,
        'added_by': report.added_by,
        'time': time_as_json(report.timestamp),
    }


def time_as_json(moment):
    return moment.isoformat() + 'Z' if moment else None      # Z means UTC
