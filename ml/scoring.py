"""Decides how urgent a place is. No AI here, only rules that people chose.

Every place gets 0 to 100 points:
  - up to 60 points for the people we can see
  - up to 40 points for the damage

Why a rule and not XGBoost? The old XGBoost model was trained on made-up numbers
from a formula like this one. It could only copy the formula, with small errors.
A rule gives the same answer every time, and anyone can check it by hand.
"""

# How serious each thing the damage model can find is.
DAMAGE_LEVEL = {
    'flood': 'moderate',
    'fire': 'moderate',
    'damaged_building': 'moderate',
    'landslide': 'severe',
}
DAMAGE_POINTS = {'none': 0, 'moderate': 25, 'severe': 40}
PEOPLE_POINTS = 60


def worst_damage(levels):
    """The most serious damage level in a list. An empty list means no damage."""
    known = [level for level in levels if level in DAMAGE_POINTS]
    return max(known, key=DAMAGE_POINTS.get, default='none')


def score(people, damage):
    """Points from 0 to 100. A higher number means go there earlier."""
    return people_points(people) + damage_points(damage)


def people_points(people):
    """people / (people + 1) gives 1/2, 2/3, 3/4, 4/5 and so on. It always grows but
    never reaches 1, so 10 people always score more than 2 people.
    """
    return PEOPLE_POINTS * people / (people + 1)


def damage_points(damage):
    return DAMAGE_POINTS.get(damage, 0)


def level(points):
    """Turn points into the word shown on the page."""
    if points >= 70:
        return 'critical'
    if points >= 50:
        return 'high'
    if points >= 25:
        return 'medium'
    return 'low'
