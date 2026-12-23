from __future__ import print_function

import json
import sys

from rpython.rtyper.lltypesystem import rffi

from rpyyarv import host_effects


def record():
    entries = {}
    last = []
    check_exits, llexternal = host_effects.check_exits, rffi.llexternal

    def checked(name, effect, raises, has_status):
        last[:] = [(host_effects.NAMES[effect], bool(raises), has_status)]
        return check_exits(name, effect, raises, has_status)

    def external(name, *args, **kwargs):
        if last:
            effect, raises, has_status = last.pop()
            entries[name] = {'class': effect, 'raises': raises,
                             'has_status': bool(has_status)}
        return llexternal(name, *args, **kwargs)

    host_effects.check_exits, rffi.llexternal = checked, external
    return entries


entries = record()
import rpyyarv.boot
import rpyyarv.host.arrays
import rpyyarv.host.objects
import rpyyarv.rubycall
from rpyyarv.boot import native

methods = [[owner, name] for owner, name, _, _, _ in native._entries]
json.dump({'entries': entries, 'native': methods}, sys.stdout, indent=1,
          sort_keys=True)
