# Keep these methods on the host even when require interception is on.
# RPyYARV runs `using` itself now; the super beside it keeps this whole
# file in CRuby (loader.py, check_refinement_call).
require_relative 'refinements_def'
using Doubler

class HostCalls
  def initialize
    super
  end

  def split(*args, **kw)
    [args, kw]
  end

  def relay(*args, **kw)
    yield(args, kw)
  end

  def nested(a, b, c, d)
    yield(a, b, c, d)
  end

  def fail_with(*args)
    raise ArgumentError, args.size.to_s
  end
end
