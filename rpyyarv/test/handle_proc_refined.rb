module Loud
  refine(String) { def loud = upcase + "!" }
end
using Loud

def keep(&b) = b
p %w[a b].map { |s| s.loud }, %w[a].each_with_object([]) { |s, a| a << s.loud }
p keep { |s| s.loud }.call("c"), "d".instance_exec(&keep { |s| loud })
