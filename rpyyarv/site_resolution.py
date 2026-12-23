from __future__ import absolute_import

from rpyyarv.rlib import always_inline, dont_look_inside, elidable


class Target(object):
    _immutable_fields_ = ['kind', 'key', 'name', 'qual', 'handle', 'resident',
                          'code']

    def __init__(self, kind, key, name, qual, handle, resident=None,
                 code=None):
        self.kind = kind
        self.key = key
        self.name = name
        self.qual = qual
        self.handle = handle
        self.resident = resident
        self.code = code


def make_site_resolver(resolve, retain=None, reside=None, code_of=None):
    class _Table(object):
        def __init__(self):
            self.tab = {}
            self.by_name = {}

    table = _Table()
    NONE = Target(-1, 0, -1, 0, 0)

    @elidable
    def _known(kind, key, name, qual, e1, e2, e3):
        return table.tab.get((kind, key, name, qual), None)

    @dont_look_inside
    def _fill(kind, key, name, qual):
        got = table.tab.get((kind, key, name, qual), None)
        if got is not None:
            return got
        handle = resolve(kind, key, name, qual)
        if handle == 0:
            got = NONE
        else:
            if retain is not None:
                retain(kind, handle)
            resident = None
            if reside is not None:
                resident = reside(kind, key, name, qual, handle)
            code = None
            if code_of is not None:
                code = code_of(handle)
            got = Target(kind, key, name, qual, handle, resident, code)
        table.tab[(kind, key, name, qual)] = got
        if name in table.by_name:
            table.by_name[name].append((kind, key, qual))
        else:
            table.by_name[name] = [(kind, key, qual)]
        return got

    def _drop(pairs):
        for k in pairs:
            if k in table.tab:
                del table.tab[k]

    class SiteResolver(object):
        @staticmethod
        @always_inline
        def find(kind, key, name, qual, e1, e2, e3):
            got = _known(kind, key, name, qual, e1, e2, e3)
            if got is None:
                got = _fill(kind, key, name, qual)
            if got is NONE:
                return None
            return got

        @staticmethod
        def forget(name, only=0):
            sites = table.by_name.get(name, None)
            if sites is None:
                return
            drop = []
            keep = []
            for site in sites:
                if only == 0 or site[1] == only:
                    drop.append((site[0], site[1], name, site[2]))
                else:
                    keep.append(site)
            _drop(drop)
            if len(keep) == 0:
                del table.by_name[name]
            else:
                table.by_name[name] = keep

        @staticmethod
        def clear():
            table.tab = {}
            table.by_name = {}

        @staticmethod
        def forget_keys(dead):
            drop = []
            for k in table.tab:
                if k[1] in dead or k[3] in dead:
                    drop.append(k)
            _drop(drop)
            for name in table.by_name.keys():
                table.by_name[name] = [s for s in table.by_name[name]
                                       if s[1] not in dead
                                       and s[2] not in dead]

        @staticmethod
        def size():
            return len(table.tab)

    return SiteResolver
