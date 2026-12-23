_ids = {}
_names = {}


class _Next(object):
    def __init__(self):
        self.mid = 0


_next = _Next()


def intern(name):
    if name in _ids:
        return _ids[name]
    mid = _next.mid
    _next.mid = mid + 1
    _ids[name] = mid
    _names[mid] = name
    return mid


def count():
    return _next.mid


def name_of(mid):
    if mid in _names:
        return _names[mid]
    return '<id %d>' % mid
