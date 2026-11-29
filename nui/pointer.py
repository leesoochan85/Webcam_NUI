"""Smoothed absolute mapping with same-edge hand re-entry."""
from math import exp
from .config import Config


def clamp(value, low=0.0, high=1.0):
    return max(low, min(high, value))


class Pointer:
    def __init__(self, config: Config):
        self.c = config
        self.value = None
        self.at = None
        self.raw = None
        self.exit_edges = set()
        self.lost_at = None
        self.offset = (0.0, 0.0)
        self.waiting = False
        self.using_target = False

    def reset(self):
        self.__init__(self.c)

    def mapped(self, x, y):
        low = self.c.edge_margin
        high = 1-low
        span = high-low
        return clamp((x-low)/span), clamp((y-low)/span)

    def mark_lost(self, now):
        if self.lost_at is not None or self.value is None or self.raw is None:
            return
        self.lost_at = now
        x, y = self.raw
        m = self.c.edge_margin + self.c.edge_reentry_band
        if x <= m:
            self.exit_edges.add("left")
        if x >= 1-m:
            self.exit_edges.add("right")
        if y <= m:
            self.exit_edges.add("top")
        if y >= 1-m:
            self.exit_edges.add("bottom")
        if self.using_target:
            return self.value
        # When the fingertip left the active rectangle, pin the real cursor
        # exactly to that edge rather than leaving a smoothing gap.
        px, py = self.value
        if x <= self.c.edge_margin:
            px = 0.0
        elif x >= 1-self.c.edge_margin:
            px = 1.0
        if y <= self.c.edge_margin:
            py = 0.0
        elif y >= 1-self.c.edge_margin:
            py = 1.0
        self.value = px, py
        return self.value

    def update(self, x, y, now, *, target=None):
        mx, my = self.mapped(x, y)
        if self.lost_at is not None:
            band = self.c.edge_margin + self.c.edge_reentry_band
            valid = {"left": x <= band, "right": x >= 1-band,
                     "top": y <= band, "bottom": y >= 1-band}
            timed_out = now-self.lost_at >= self.c.edge_reentry_timeout
            if self.exit_edges and not timed_out and not all(valid[e] for e in self.exit_edges):
                self.waiting = True
                return None
            self.exit_edges.clear()
            self.waiting = False
        resuming = target is None and (self.lost_at is not None or self.using_target)
        if resuming:
            # Resume fingertip tracking from the current cursor location.
            self.offset = (self.value[0]-mx, self.value[1]-my)
            self.at = now
        self.lost_at = None
        self.using_target = target is not None

        dt = min(max(now-(self.at if self.at is not None else now), 0), 0.1)
        edge_x = edge_y = False
        if target is None:
            # Keep the first resumed frame anchored, then honor deliberate edge positions.
            edge_x = not resuming and mx in (0.0, 1.0)
            edge_y = not resuming and my in (0.0, 1.0)
            decay = exp(-dt/0.3)
            ox, oy = self.offset
            ox, oy = (0.0 if edge_x else ox*decay, 0.0 if edge_y else oy*decay)
            self.offset = (ox, oy)
            target = (mx+ox, my+oy)
        tx, ty = target
        tx, ty = clamp(tx), clamp(ty)

        alpha = 1-exp(-dt/self.c.smoothing_tau)
        if self.value is None:
            self.value = (tx, ty)
        else:
            px, py = self.value
            self.value = (tx if edge_x else px+alpha*(tx-px),
                          ty if edge_y else py+alpha*(ty-py))
        self.at, self.raw = now, (x, y)
        return self.value
