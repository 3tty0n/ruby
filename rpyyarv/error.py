class RPyYarvError(Exception):
    def __init__(self, msg):
        self.msg = msg


class UnsupportedOperation(RPyYarvError):
    pass


class GuestExit(Exception):
    def __init__(self, value):
        self.value = value


class RubyException(GuestExit):
    pass


class LoadError(RPyYarvError):
    pass


class _Errinfo(object):
    def __init__(self):
        self.stack = []


errinfos = _Errinfo()
