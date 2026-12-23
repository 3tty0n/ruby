require 'tmpdir'
require 'fileutils'

dir = File.realpath(Dir.mktmpdir('rqi'))
at_exit { FileUtils.rm_rf(dir) }
$LOAD_PATH.unshift(dir)
40.times {|i| File.write("#{dir}/one#{i}.rb", "$sum = ($sum || 0) + #{i}") }
File.write("#{dir}/bad.rb", 'raise "bad"')
20000.times {|i| $LOADED_FEATURES << "/none#{i}/x#{i}.rb" }
require 'one0'

GC.start
Thread.list.each {|t| t.kill.join unless t == Thread.main }
GC.disable
grown = lambda do |&work|
  before = GC.stat(:malloc_increase_bytes)
  work.call
  GC.stat(:malloc_increase_bytes) - before
end
one = grown.call { $LOADED_FEATURES << '/one/more.rb'; require 'one1' }
many = grown.call { (2...40).each {|i| require "one#{i}" } }
failing = grown.call { 38.times { begin; require 'bad'; rescue RuntimeError; end } }
GC.enable
p one > 1_000_000, many < one * 3, failing < one * 3
p $sum
