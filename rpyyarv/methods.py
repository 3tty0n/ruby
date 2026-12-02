"""Methods and method tables.
"""

from rpyyarv import symbols
from rpyyarv.error import UnsupportedOperation
from rpyyarv.objects.base import W_Root


class W_Method(W_Root):
    _immutable_fields_ = ['mid', 'private']

    def __init__(self, mid, private=False):
        self.mid = mid
        self.private = private

    def repr(self):
        return '<W_Method %s>' % symbols.name_of(self.mid)


class W_Undefined(W_Method):
    pass


class W_ISeqMethod(W_Method):
    _immutable_fields_ = ['w_iseq', 'cref', 'w_owner', 'delegated']

    def __init__(self, mid, w_iseq, private=False, cref=None, w_owner=None,
                 delegated=False):
        W_Method.__init__(self, mid, private)
        self.w_iseq = w_iseq
        self.cref = cref
        self.w_owner = w_owner
        # --delegate: CRuby runs this method; see delegation.py
        self.delegated = delegated

    def repr(self):
        return '<W_ISeqMethod %s>' % self.w_iseq.name


class W_CFunc(W_Method):
    def __init__(self, mid, arity, private=False):
        W_Method.__init__(self, mid, private)
        self.arity = arity      # -1 takes any number of arguments

    def call(self, w_recv, args_w, w_block):
        raise UnsupportedOperation("'%s' has no body"
                                   % symbols.name_of(self.mid))


class W_FrameFunc(W_CFunc):
    # Reads the caller's frame, which only a direct call through invoke has
    def call(self, w_recv, args_w, w_block):
        raise UnsupportedOperation('%s through send is not supported yet'
                                   % symbols.name_of(self.mid))

    def call_from(self, frame, iseq, args_w):
        raise NotImplementedError

class MethodTable(object):
    def __init__(self):
        self.methods = {}

    def define(self, mid, w_method):
        self.methods[mid] = w_method

    def lookup(self, mid):
        return self.methods.get(mid, None)
