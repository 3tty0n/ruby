require_relative 'worker_def'

# An unrelated constructor alongside Thread.current must not delegate main.
main = Thread.current
worker = Worker.new(37)
raise unless worker.run(3) == [42, 42] && Thread.current == main
puts :ok
