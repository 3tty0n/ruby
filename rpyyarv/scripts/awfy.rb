#!/usr/bin/env ruby
# frozen_string_literal: true

build = ENV.fetch("RPYYARV_BUILD", File.expand_path("../../build", __dir__))
exec(File.join(build, "ruby"), File.join(__dir__, "bench.rb"),
     "--suite", "awfy", *ARGV)
