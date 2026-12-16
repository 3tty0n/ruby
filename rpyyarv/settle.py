from __future__ import absolute_import

from rpyyarv.rlib import hint


def make_settle_returning(outlives):
    def settle_returning(frame):
        if outlives(frame):
            hint(frame, force_virtualizable=True)
    return settle_returning
