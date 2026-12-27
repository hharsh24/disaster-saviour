"""The rules for sending teams. Every test is a small emergency."""
from types import SimpleNamespace

from plan import make_plan


def zone(number, people=0, damage='none', north=0):
    """A place. north is how many degrees it is north of the start."""
    return SimpleNamespace(id=number, lat=north, long=0, victim_count=people, severity_label=damage)


def team(name, carries=10, north=0, at=None):
    return SimpleNamespace(name=name, lat=north, long=0, carries=carries, zone_id=at)


def orders(places, teams):
    """The plan as short text, such as 'A>1'."""
    steps, _ = make_plan(places, teams)
    return [f"{step['team'].name}>{step['zone'].id}" for step in steps]


def waiting(places, teams):
    _, still_waiting = make_plan(places, teams)
    return [(item['zone'].id, item['people']) for item in still_waiting]


def test_one_team_goes_to_the_most_urgent_place_even_if_it_is_far():
    places = [zone(1, 0, 'moderate', north=0.01), zone(2, 5, 'severe', north=1)]
    assert orders(places, [team('A')]) == ['A>2']
    assert waiting(places, [team('A')]) == [(1, 0)]


def test_the_nearest_free_team_goes():
    assert orders([zone(1, 3, north=1)], [team('Far'), team('Near', north=0.9)]) == ['Near>1']


def test_the_urgent_place_takes_the_nearest_team_first():
    places = [zone(1, 1, 'none', north=0.1), zone(2, 5, 'severe', north=0.2)]
    assert orders(places, [team('A', north=0.15), team('B', north=5)]) == ['A>2', 'B>1']


def test_equal_places_share_teams_by_shortest_trip():
    places = [zone(1, 2, 'severe', north=0), zone(2, 2, 'severe', north=1)]
    assert sorted(orders(places, [team('North', north=1), team('South', north=0)])) == ['North>2', 'South>1']


def test_a_big_group_gets_a_second_team():
    places = [zone(1, 10, 'severe'), zone(2, 0, 'moderate')]
    teams = [team('A', carries=6), team('B', carries=6, north=0.1), team('C', north=0.2)]
    assert orders(places, teams) == ['A>1', 'B>1', 'C>2']


def test_an_urgent_place_goes_before_the_second_team_for_a_big_group():
    places = [zone(1, 7, 'none'), zone(2, 2, 'severe')]
    teams = [team('A', carries=6), team('B', carries=6, north=0.1), team('C', carries=6, north=0.2)]
    assert orders(places, teams) == ['A>2', 'B>1', 'C>1']


def test_one_big_team_goes_instead_of_two_small_ones():
    places = [zone(1, 8, 'severe'), zone(2, 3, 'none')]
    teams = [team('Small', carries=6, north=0.01), team('Big', carries=12, north=0.1)]     # 1 km and 11 km
    assert orders(places, teams) == ['Big>1', 'Small>2']
    assert waiting(places, teams) == []
    assert make_plan(places, teams)[0][0]['is_nearest'] is False


def test_people_do_not_wait_for_a_big_team_that_is_far_away():
    teams = [team('Small', carries=6, north=0.01), team('Big', carries=12, north=0.5)]      # 1 km and 56 km
    assert orders([zone(1, 8, 'severe')], teams) == ['Small>1', 'Big>1']


def test_people_who_do_not_fit_are_still_waiting():
    assert waiting([zone(1, 10, 'severe')], [team('A', carries=6)]) == [(1, 4)]


def test_no_team_is_wasted_on_a_place_with_nothing():
    places = [zone(1), zone(2, 1)]
    assert orders(places, [team('A'), team('B')]) == ['A>2']
    assert waiting(places, [team('A'), team('B')]) == []


def test_a_place_with_enough_help_gets_no_more():
    assert orders([zone(1, 3, 'severe')], [team('A', at=1), team('B')]) == []


def test_team_moves_from_a_calm_place_to_a_critical_one():
    places = [zone(1, 0, 'moderate'), zone(2, 1, 'none'), zone(3, 4, 'severe')]
    teams = [team('A', at=2), team('B', at=1)]
    steps, still_waiting = make_plan(places, teams)
    assert [(s['team'].name, s['from_zone_id'], s['zone'].id) for s in steps] == [('B', 1, 3)]
    assert [item['zone'].id for item in still_waiting] == [1]        # zone 1 lost its team


def test_a_team_never_leaves_a_critical_place():
    assert orders([zone(1, 1, 'severe'), zone(2, 9, 'severe')], [team('A', at=1)]) == []


def test_a_team_does_not_move_if_another_team_is_free():
    assert orders([zone(1, 0, 'moderate'), zone(2, 4, 'severe')], [team('A', at=1), team('B')]) == ['B>2']


def test_nothing_to_do():
    assert make_plan([], []) == ([], [])
    assert make_plan([], [team('A')]) == ([], [])
    assert waiting([zone(1, 2)], []) == [(1, 2)]
