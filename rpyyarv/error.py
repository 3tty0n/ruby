class RPyYarvError(Exception):
    def __init__(self, msg):
        self.msg = msg


class UnsupportedOperation(RPyYarvError):
    pass


class GuestExit(Exception):
    def __init__(self, value):
        self.value = value


class RubyException(GuestExit):
    def __init__(self, value, name):
        GuestExit.__init__(self, value)
        self.name = name


class LoadError(RPyYarvError):
    pass


class _Errinfo(object):
    def __init__(self):
        self.stack = []


errinfos = _Errinfo()
