"""Does the plan help? Tries it on 1,000 made-up disasters: python simulate.py

Every disaster has 6 to 12 places and only 2 to 5 teams, in an area of about 50 x 50 km.
"First reported, first helped" means no scores: the nearest team goes to the oldest report.
"""
import random
from types import SimpleNamespace

from ml.scoring import level
from plan import distance, make_plan
from zones import points_of


def make_disaster(number):
    pick = random.Random(number)        # the same number always gives the same disaster
    places = [SimpleNamespace(id=i, lat=pick.uniform(0, 0.45), long=pick.uniform(0, 0.45),
                              victim_count=pick.choice([0, 0, 1, 2, 3, 5, 8, 12, 20]),
                              severity_label=pick.choice(['none', 'moderate', 'severe']))
              for i in range(pick.randint(6, 12))]
    teams = [SimpleNamespace(name=str(i), lat=pick.uniform(0, 0.45), long=pick.uniform(0, 0.45),
                             carries=pick.choice([4, 6, 6, 8, 12, 20]), zone_id=None)
             for i in range(pick.randint(2, 5))]
    return places, teams


def first_reported_first_helped(places, teams):
    free = list(teams)
    for zone in places[:len(teams)]:
        team = min(free, key=lambda team: distance(team, zone))
        free.remove(team)
        yield team, zone


def our_plan(places, teams):
    steps, _ = make_plan(places, teams)
    return [(step['team'], step['zone']) for step in steps]


def show(name, rule, disasters):
    people = saved = critical = critical_helped = 0
    for places, teams in disasters:
        seats = {}
        for team, zone in rule(places, teams):
            seats[zone.id] = seats.get(zone.id, 0) + team.carries
        for zone in places:
            people += zone.victim_count
            saved += min(zone.victim_count, seats.get(zone.id, 0))
            if level(points_of(zone)) == 'critical':
                critical += 1
                critical_helped += zone.id in seats
    print(f'{name:<30} {saved / people:>18.0%} {critical_helped / critical:>28.0%}')


if __name__ == '__main__':
    disasters = [make_disaster(number) for number in range(1000)]
    print(f"{'':<30} {'People with a seat':>18} {'Critical places with a team':>28}")
    show('First reported, first helped', first_reported_first_helped, disasters)
    show('Our plan', our_plan, disasters)
