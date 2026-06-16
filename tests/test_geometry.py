from src.geometry import angle_degrees, distance, midpoint


def test_distance():
    assert round(distance((0, 0), (3, 4)), 3) == 5.0


def test_midpoint():
    assert midpoint((0, 0), (2, 2)) == (1.0, 1.0)


def test_angle_right():
    assert round(angle_degrees((1, 0), (0, 0), (0, 1))) == 90
