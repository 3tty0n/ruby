from rpyyarv.objects.base import W_Root
from rpyyarv.objects.transparent import w_nil
from rpyyarv.rlib import compute_unique_id, elidable, promote, unroll_safe


class IvarMap(object):
    # Objects that set the same instance variables in the same order share one
    _immutable_fields_ = ['indexes', 'size']

    def __init__(self, indexes):
        self.indexes = indexes
        self.size = len(indexes)
        self.transitions = {}

    @elidable
    def find_index(self, mid):
        return self.indexes.get(mid, -1)

    @elidable
    def with_ivar(self, mid):
        new_map = self.transitions.get(mid, None)
        if new_map is None:
            indexes = self.indexes.copy()
            indexes[mid] = self.size
            new_map = IvarMap(indexes)
            self.transitions[mid] = new_map
        return new_map


EMPTY_MAP = IvarMap({})


class W_Object(W_Root):
    def __init__(self, w_class):
        self.w_class = w_class
        self.ivar_map = EMPTY_MAP
        self.storage_w = []

    def get_ivar(self, mid):
        index = promote(self.ivar_map).find_index(mid)
        if index < 0:
            return w_nil
        return self.storage_w[index]

    @unroll_safe
    def set_ivar(self, mid, w_value):
        ivar_map = promote(self.ivar_map)
        index = ivar_map.find_index(mid)
        if index >= 0:
            self.storage_w[index] = w_value
            return
        new_map = ivar_map.with_ivar(mid)
        storage_w = [w_nil] * new_map.size
        for i in range(ivar_map.size):
            storage_w[i] = self.storage_w[i]
        storage_w[ivar_map.size] = w_value
        self.storage_w = storage_w
        self.ivar_map = new_map

    def getclass(self):
        return self.w_class

    def to_s_str(self):
        # CRuby prints the object's address, which no two runs share either
        digits = '%x' % compute_unique_id(self)
        return '#<%s:0x%s%s>' % (self.w_class.name, '0' * (16 - len(digits)),
                                 digits)

    def repr(self):
        return '#<%s>' % self.w_class.name
