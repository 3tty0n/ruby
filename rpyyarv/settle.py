"""Writing a frame back in the trace when it returns, if it outlives the call.

Independent of the guest language. A virtualizable frame that compiled code
finishes keeps vable_token set on the finished jitframe. The next access
from outside forces the fields out of the resume data. That is a lot of
work for a frame that something keeps after the call (a closure's defining
frame). Forced by the trace as the frame's last access, the fields are
stored directly and the token is cleared, so nothing is left to force.

The factory runs at translation time. See virtualization.org ("Settling a
captured frame before it returns").
"""
from __future__ import absolute_import

from rpyyarv.rlib import hint


def make_settle_returning(outlives):
    """outlives(frame) -> True when something may read the frame after
    it returns. Contract: call settle_returning(frame) after the last read
    or write of the frame on the return path. A later access in the same
    trace makes the frame standard again and re-arms the token. A frame
    that does not outlive the call is left alone and stays virtual."""
    def settle_returning(frame):
        if outlives(frame):
            hint(frame, force_virtualizable=True)
    return settle_returning
