require 'objspace'
at_exit do
  GC.compact
  File.open(ENV.fetch('PINSTAT_OUT'), 'w') do |f|
    ObjectSpace.dump_all(output: f)
  end
end
