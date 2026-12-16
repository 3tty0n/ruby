"""Typed site resolution, independent of the guest language.

A site names something by a key, a name and a qualifier. The key is a trace
constant (a receiver class, a lexical class); the name is green; the
qualifier is a constant of the site (the owner a super resumes after, or 0).
The site asks one resolver, under a request kind the guest numbers, and gets
one immutable Target or None.

    observe    resolve(kind, key, name, qual) runs once, off trace
    validate   an answer is reused while the epochs passed to find are the
               same objects; the guest replaces one to kill the traces that
               folded it, and calls forget, clear or forget_keys so the
               interpreter refills
    specialize a hit folds: every field of the Target is a trace constant
    recover    None, or a Target whose entry later declines, sends the site
               to its ordinary path having done no guest-visible work

The factory runs at translation time. Imports only rpyyarv.rlib.
"""
from __future__ import absolute_import

from rpyyarv.rlib import always_inline, dont_look_inside, elidable


class Target(object):
    """What a site resolved to: the request, the triple that named it and
    the host's handle for the answer (a nonzero word)."""
    _immutable_fields_ = ['kind', 'key', 'name', 'qual', 'handle']

    def __init__(self, kind, key, name, qual, handle):
        self.kind = kind
        self.key = key
        self.name = name
        self.qual = qual
        self.handle = handle


def make_site_resolver(resolve, retain=None):
    """Bind the guest's producers at translation time.

    resolve(kind, key, name, qual): the handle the host gives for the site,
      or 0 when it offers none (the site then takes its ordinary path). Must
      not run guest code; may allocate host memory.
    retain(kind, handle): once per answer the table takes. A handle must
      stay valid and unmoved while a table entry or a trace holds it.

    Each answer is constant while the three epochs passed to find are the
    same objects. The resolver never decides validity itself.
    """
    class _Table(object):
        def __init__(self):
            self.tab = {}       # (kind, key, name, qual) -> Target or NONE
            self.by_name = {}   # name -> [(kind, key, qual), ...]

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
            got = Target(kind, key, name, qual, handle)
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
            """The Target for the site, or None for its ordinary path."""
            got = _known(kind, key, name, qual, e1, e2, e3)
            if got is None:
                got = _fill(kind, key, name, qual)
            if got is NONE:
                return None
            return got

        @staticmethod
        def forget(name, only=0):
            """Drop every answer naming name; only: just those for that key."""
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
            """Keys or qualifiers the host has freed, before it reuses them."""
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
