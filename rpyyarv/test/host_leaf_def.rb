# Deliberately host-owned. The cold path uses a lexical refinement that
# the caller's interpreter cannot see. RPyYARV runs `using` itself now, so
# the super beside it keeps this whole file in CRuby (loader.py,
# check_refinement_call): the TracePoint :call check needs a host-run tag.
require_relative "refinements_def"
using Doubler

class HostLeaf
  def initialize
    super
  end

  def tag
    :original
  end
  alias old_tag tag

  def read
    @cached
  end

  def memo
    @cached ||= 7.doubled
  end

  def clear
    @cached = false
  end

  def optional(x = 9.doubled)
    x
  end

  def side_effect
    @count = (@count || 0) + 1
    :result
  end

  attr_reader :count

  private def secret
    :private
  end

  def self.explicit_secret(obj)
    obj.secret
  end

  def self.watch
    @seen = 0
    @trace = TracePoint.new(:call) do |tp|
      @seen += 1 if tp.method_id == :tag && tp.defined_class == HostLeaf
    end
    @trace.enable
  end

  def self.observed
    @trace.disable
    @seen
  end
end
