"""Statistics on a list of shots. Nothing here is stored: it is always
calculated from the positions, so rules can be changed afterwards."""
from math import hypot


def group(shots):
    """Mean distance from the centre, mean point of impact, group size (mm)."""
    n = len(shots)
    if not n:
        return {"count": 0}
    mx = sum(s["x"] for s in shots) / n
    my = sum(s["y"] for s in shots) / n
    return {
        "count": n,
        "mean_distance": sum(hypot(s["x"], s["y"]) for s in shots) / n,
        "mean_x": mx,
        "mean_y": my,
        # largest distance between the centres of two holes
        "group_size": max((hypot(a["x"] - b["x"], a["y"] - b["y"])
                           for i, a in enumerate(shots) for b in shots[:i]),
                          default=None),
    }
