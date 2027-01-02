"""Simulated shots, in place of the microphones and the solver."""
import random


def shot(shooter_id):
    """A normal spread around a small aiming error, the same for a shooter."""
    own = random.Random(shooter_id)
    bias = own.uniform(-10, 10), own.uniform(-10, 10)
    spread = own.uniform(6, 13)
    clip = lambda v: max(-68.0, min(68.0, v))
    bad = random.random() < 0.05  # now and then a poor measurement
    return {
        "x": round(clip(random.gauss(bias[0], spread)), 2),
        "y": round(clip(random.gauss(bias[1], spread)), 2),
        "residual_us": round(random.uniform(9, 30) if bad
                             else random.uniform(0.5, 3), 2),
        "temperature_c": 20.0,
    }
