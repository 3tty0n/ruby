from __future__ import absolute_import

from rpyyarv.rlib import JitDriver, NULL_GCREF


class EntryTarget(object):
    entry_cell = NULL_GCREF
    entry_shape = -1

    def keep_entry(self, cell, shape):
        self.entry_cell = cell
        self.entry_shape = shape


class _Portals(object):
    def __init__(self):
        self.count = 0


_portals = _Portals()
MAX_PORTALS = 4


def make_entry_portal(name, activate, describe):
    tag = _portals.count
    _portals.count += 1
    assert tag < MAX_PORTALS

    def get_printable_location(shape, target):
        return '%s/%d %s' % (name, shape, describe(target))

    def get_cached_jitcell(shape, target):
        if target.entry_shape == shape * MAX_PORTALS + tag:
            return target.entry_cell
        return NULL_GCREF

    def set_cached_jitcell(cell, shape, target):
        target.keep_entry(cell, shape * MAX_PORTALS + tag)

    driver = JitDriver(greens=['shape', 'target'],
                       reds=['recv', 'argv', 'context'], name=name,
                       get_printable_location=get_printable_location,
                       get_cached_jitcell=get_cached_jitcell,
                       set_cached_jitcell=set_cached_jitcell)

    def enter(shape, target, recv, argv, context):
        driver.jit_merge_point(shape=shape, target=target, recv=recv,
                               argv=argv, context=context)
        return activate(shape, target, recv, argv, context)

    return enter, driver
