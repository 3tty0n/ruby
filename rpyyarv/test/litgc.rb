def run(n)
  r = nil
  n.times { r = yield }
  r
end
c = -> { "café".start_with?("é") }
20.times { p run(3000, &c) }
