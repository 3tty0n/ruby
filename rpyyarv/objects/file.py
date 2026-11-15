import os

from rpyyarv import symbols
from rpyyarv.error import UnsupportedOperation
from rpyyarv.methods import W_CFunc
from rpyyarv.objects.string import W_String
from rpyyarv.objects.transparent import describe_conversion, w_false, w_true


def path_string(w_path):
    if not isinstance(w_path, W_String):
        raise UnsupportedOperation('no implicit conversion of %s into String'
                                   % describe_conversion(w_path))
    s = w_path.str_w()
    if '\x00' in s:
        raise UnsupportedOperation('path name contains null byte')
    return s


def dirname_of(s):
    n = len(s)
    root = 0
    while root < n and s[root] == '/':
        root += 1
    name = root - 1 if root > 1 else 0
    p = root
    i = root
    while i < n:
        if s[i] == '/':
            sep = i
            while i < n and s[i] == '/':
                i += 1
            if i < n:
                p = sep
        else:
            i += 1
    if p == name:
        return '.'
    assert 0 <= name <= p
    return s[name:p]


class W_FileExist(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        try:
            os.stat(path_string(args_w[0]))
        except OSError:
            return w_false
        return w_true


class W_FileDirname(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        w_path = args_w[0]
        s = path_string(w_path)
        assert isinstance(w_path, W_String)
        return W_String(dirname_of(s), w_path.encoding)


class W_FileNew(W_CFunc):
    def call(self, w_recv, args_w, w_block):
        raise UnsupportedOperation('File.new is not supported yet')


def install(w_class):
    w_single = w_class.singleton_class()
    for name, cls, arity in [('exist?', W_FileExist, 1),
                             ('dirname', W_FileDirname, 1),
                             ('new', W_FileNew, -1)]:
        mid = symbols.intern(name)
        w_single.add_method(mid, cls(mid, arity))
