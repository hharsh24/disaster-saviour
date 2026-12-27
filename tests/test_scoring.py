"""The rules that decide which place is most urgent."""
from ml.scoring import level, score, worst_damage


def test_more_people_is_always_more_urgent():
    for damage in ('none', 'moderate', 'severe'):
        points = [score(people, damage) for people in range(200)]
        assert points == sorted(set(points))        # always going up, never equal


def test_ten_people_beat_two_people():
    assert score(10, 'severe') > score(2, 'severe')


def test_flood_is_not_the_same_as_nothing():
    assert level(score(0, 'moderate')) == 'medium'
    assert level(score(0, 'none')) == 'low'


def test_order_we_chose():
    people_in_danger = score(2, 'severe')
    many_people_no_damage = score(8, 'none')
    damage_nobody_seen = score(0, 'severe')
    assert people_in_danger > many_people_no_damage > damage_nobody_seen


def test_critical_needs_a_person():
    assert level(score(0, 'severe')) != 'critical'
    assert level(score(1, 'severe')) == 'critical'


def test_score_stays_between_0_and_100():
    assert score(0, 'none') == 0
    assert score(100_000, 'severe') < 100


def test_worst_damage():
    assert worst_damage([]) == 'none'
    assert worst_damage(['moderate', 'severe', 'none']) == 'severe'
    assert worst_damage(['minor', None]) == 'none'      # names from old versions
