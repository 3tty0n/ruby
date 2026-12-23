require "timeout"

SLOW = Regexp.new("(?=(a+))\\1*(a|b|ab)*(\\1)c")
TEXT = "a" * 40_000 + "b" * 500_000 + "d"
SHORT = /\A[a-z]+\z/

class Late < StandardError; end

def searches(n) = n.times.count { SHORT.match?("abc") && "abc".match?(SHORT) }

def interrupted
  yield
  :finished
rescue Late, Timeout::Error => e
  e.class
end

p searches(2000)
trap(:USR1) { raise Late }
sender = "sleep 0.3; kill -USR1 #{Process.pid}"
p interrupted { spawn(sender); SLOW.match?(TEXT) }
Process.wait
p interrupted { spawn(sender); TEXT.match?(SLOW) }
Process.wait
p interrupted { Timeout.timeout(0.3) { SLOW.match?(TEXT) } }
ran = 0
trap(:USR1) { ran += 1; Regexp.timeout = 0.2 }
trap(:USR2) { raise Late }
p interrupted { spawn("#{sender}; sleep 0.3; kill -USR2 #{Process.pid}"); SLOW.match?(TEXT) }
Process.wait
p ran, Regexp.timeout
p searches(2000)
