def rechk(tag)
  begin; raise; rescue => e; puts "#{tag}: #{e.class}(#{e.message})"; end
end
begin
  raise "outer"
rescue
  e = RuntimeError.new("x")
  rechk(:start)
  e == nil
  rechk(:exc_eq_nil)
  [e].include?(nil)
  rechk(:include_nil)
  Integer("nope") rescue nil
  rechk(:bad_integer)
  class FreshClass; end
  rechk(:classdef)
  p $!.message
end
p $!

begin
  begin
    raise "inner"
  rescue
    def reraise; raise; end
    begin; reraise; rescue => e; p [:bare, e.message]; end
    raise ArgumentError, "outer"
  end
rescue => e
  p [e.class, e.cause.class, e.cause.message]
end
