require 'tmpdir'
require 'fileutils'

dir = File.realpath(Dir.mktmpdir('rqt'))
at_exit { FileUtils.rm_rf(dir) }
$LOAD_PATH.unshift(dir)
File.write("#{dir}/slow.rb", 'Thread.pass; sleep 0.05; $slow = ($slow || 0) + 1')
File.write("#{dir}/main_slow.rb", <<~RUBY)
  $started = true
  sleep 0.05
  $main_slow = ($main_slow || 0) + 1
RUBY
File.write("#{dir}/nested.rb", 'require "leaf"; $nested = $leaf')
File.write("#{dir}/leaf.rb", '$leaf = 7')
File.write("#{dir}/bad.rb", 'raise "bad"')
File.write("#{dir}/racers.rb", <<~RUBY)
  $racers = Array.new(3) { Thread.new { require('slow') && $slow } }.map(&:value)
  $nesting = Thread.new { [require('nested'), $nested, require('leaf')] }.value
  $failing = Thread.new { begin; require 'bad'; rescue => e; e.message; end }.value
  $waiter = Thread.new { Thread.pass until $started; [require('main_slow'), $main_slow] }
RUBY
p require('racers'), $racers.count(1), $racers.count(false), $slow
p $nesting, $failing
p require('main_slow'), $waiter.value, $main_slow
p require('slow'), require('leaf'), require('nested')
begin
  require 'bad'
rescue => e
  p e.message
end
