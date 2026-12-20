import math

def _thermal(room, ac, minutes):
    temp, outside = float(room["temp"]), float(room.get("outdoor", 32))
    energy = loss = elapsed = 0.0
    points = []
    while elapsed < minutes:
        dt = min(1.0, minutes - elapsed)
        temp += (0.012 * (outside - temp) + 0.004 * bool(room["occupied"])) * dt
        if ac is not None:
            cooling = min(0.17 * dt, max(0.0, temp - ac))
            energy += (0.045 * dt + 0.955 * cooling / 0.17) / 60
            temp -= cooling
        elapsed += dt
        loss += abs(temp - room.get("_target", temp)) * dt
        if elapsed % 5 == 0 or elapsed == minutes:
            points.append((elapsed, temp, energy))
    return temp, energy, loss, points


def step(room, action, minutes):
    if not math.isfinite(minutes) or minutes < 0:
        raise ValueError("经过时间必须为非负有限值")
    temp, energy, _, _ = _thermal(room, action["ac"], minutes)
    return temp, energy + 0.02 * action["light"] / 100 * minutes / 60

