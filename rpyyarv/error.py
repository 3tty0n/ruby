class RPyYarvError(Exception):
    def __init__(self, msg):
        self.msg = msg


class UnsupportedOperation(RPyYarvError):
    pass


class RubyException(Exception):
    def __init__(self, value, name):
        self.value = value
        self.name = name


class LoadError(RPyYarvError):
    pass


class _Errinfo(object):
    def __init__(self):
        self.stack = []


errinfos = _Errinfo()
