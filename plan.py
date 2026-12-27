"""Suggests which team should go where when there are more places than teams.

Rule 1: the place with the most points gets a team first.
Rule 2: the nearest free team goes there. A team that cannot carry everyone counts as
        15 km farther away, so one big team can go instead of two small ones.
Rule 3: if a team cannot carry everyone, the place keeps points for the people who are
        left. It gets a second team only if it is still more urgent than the other places.
Rule 4: if no team is free and a Critical place has nobody, take a team from a place
        that is not Critical.

This is only a suggestion. The coordinator decides: accept it, choose another team, or send nobody.
"""
from itertools import product

from ml.scoring import level, score
from zones import metres_between, points_of

# How much farther a big team may travel so that we do not need two teams. This is a choice,
# not a measured number: with a higher number we use fewer teams, but people wait longer.
TOO_SMALL_METRES = 15_000


def make_plan(places, teams):
    """Return (steps, still_waiting).

    places: zones that are waiting for help. teams: all teams, free and busy.
    steps: who to send where, most urgent first.
    still_waiting: places that need more help than we have, most urgent first.
    """
    place = {zone.id: zone for zone in places}
    helpers = {zone.id: [team for team in teams if team.zone_id == zone.id] for zone in places}
    free = [team for team in teams if team.zone_id is None]
    can_move = [team for team in teams
                if team.zone_id in place and level(points_of(place[team.zone_id])) != 'critical']
    steps = []

    def points(zone):
        return points_needed(zone, helpers[zone.id])

    def most_urgent():
        """The places with the most points. More than one if they are equal."""
        top = max(map(points, places), default=0)
        return [zone for zone in places if points(zone) == top > 0]

    def trip(team, zone):
        """The distance, plus 15 km if this team is too small for the people who are left."""
        too_small = team.carries < people_left(zone, helpers[zone.id])
        return distance(team, zone) + (TOO_SMALL_METRES if too_small else 0)

    def send(team, zone, choices):
        metres = distance(team, zone)
        steps.append({'team': team, 'zone': zone, 'from_zone_id': team.zone_id,
                      'people': people_left(zone, helpers[zone.id]), 'metres': metres,
                      'is_nearest': all(distance(other, zone) >= metres for other in choices)})
        helpers[zone.id].append(team)

    while free and (urgent := most_urgent()):                               # rules 1, 2 and 3
        team, zone = min(product(free, urgent), key=lambda pair: trip(*pair))
        send(team, zone, free)
        free.remove(team)

    while can_move and (urgent := most_urgent()) and level(points(urgent[0])) == 'critical':    # rule 4
        team, zone = min(product(can_move, urgent),
                         key=lambda pair: (points_of(place[pair[0].zone_id]), trip(*pair)))
        helpers[team.zone_id].remove(team)
        send(team, zone, can_move)
        can_move.remove(team)

    still_waiting = [{'zone': zone, 'people': people_left(zone, helpers[zone.id])}
                     for zone in sorted(places, key=points, reverse=True) if points(zone) > 0]
    return steps, still_waiting


def people_left(zone, helpers):
    """How many people have no team yet."""
    return max(0, zone.victim_count - sum(team.carries for team in helpers))


def points_needed(zone, helpers):
    """Points for the help a place still needs. 0 means it needs no more teams."""
    if not helpers:
        return points_of(zone)
    left = people_left(zone, helpers)
    return score(left, zone.severity_label) if left else 0


def distance(team, zone):
    return metres_between(team.lat, team.long, zone.lat, zone.long)
