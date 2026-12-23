TOP     := $(abspath $(CURDIR)/..)
BUILD   := $(TOP)/build
ARCHDIR := $(patsubst %/ruby/config.h,%,\
             $(firstword $(wildcard $(BUILD)/.ext/include/*/ruby/config.h)))
OS      := $(shell uname -s)
# The host CRuby is BUILD's srcdir; host/$(HOST_TAG)/ describes it.
HOST_SRC := $(or $(shell cd "$(BUILD)" 2>/dev/null && \
              cd "`sed -n 's/^srcdir *= *//p' Makefile`" 2>/dev/null && pwd),$(TOP))
HOST_TAG := $(shell awk '/define RUBY_API_VERSION_MAJOR/ { a = $$3 } \
              /define RUBY_API_VERSION_MINOR/ { b = $$3 } END { print "v" a "_" b }' \
              "$(HOST_SRC)/include/ruby/version.h")
# The cruby reference needs this to find lib/ and the built extensions; rpyyarv derives the same set from RPYYARV_BUILD.
UNINSTALLED_RUBYLIB := $(HOST_SRC)/lib:$(BUILD)/.ext/common:$(BUILD):$(BUILD)/.ext/$(notdir $(ARCHDIR))

CFLAGS  += -Wall -Wextra -g -O0
# $(HOST_SRC) and $(BUILD) are on the path for shape.h and the generated id.h.
CPPFLAGS+= -I$(HOST_SRC)/include -I$(ARCHDIR) -I$(CURDIR) -I$(HOST_SRC) -I$(BUILD)
LDFLAGS += -L$(BUILD) -Wl,-rpath,$(BUILD)

ifeq ($(OS),Darwin)
SOEXT   := dylib
SOVER   := $(patsubst $(BUILD)/libruby.%.dylib,%,$(firstword $(wildcard $(BUILD)/libruby.*.dylib)))
LIBRUBY := $(BUILD)/libruby.$(SOVER).dylib
LDLIBS  += -lruby.$(SOVER)
SHARED  := -dynamiclib
LIBPATH := DYLD_LIBRARY_PATH=$(BUILD)
LDFLAGS += -Wl,-headerpad_max_install_names

define fix_install_name
	@[ -e "$(1)" ] || exit 0; \
	 cur=`otool -L "$(1)" | awk '/libruby\..*\.dylib/ { print $$1; exit }'`; \
	 if [ -n "$$cur" ] && [ "$$cur" != "$(LIBRUBY)" ]; then \
	   install_name_tool -change "$$cur" "$(LIBRUBY)" "$(1)"; \
	 fi
endef
else
SOEXT   := so
LIBRUBY := $(firstword $(wildcard $(BUILD)/libruby.so))
LDLIBS  += -lruby
LDFLAGS += -Wl,-rpath,'$$ORIGIN'
SHARED  := -shared -fPIC
LIBPATH := LD_LIBRARY_PATH=$(BUILD)
define fix_install_name
endef
endif

SHIM    := librpyyarv_boot.$(SOEXT)
PYPY    ?= ./pypy
# The RPython base the paper's binaries were translated from.
PYPY_REPO   ?= https://github.com/pypy/pypy
PYPY_COMMIT ?= 4eeb73ca9598d4743be0c8e452bf7850b7a17630
RUBY_BENCH ?= $(CURDIR)/ruby-bench
RUBY_BENCH_REPO ?= https://github.com/ruby/ruby-bench
RUBY_BENCH_COMMIT ?= 09b76c8b0f94c8182080cdae01e95151f0e22dd9
# scripts/bench.rb reads AWFY from here only.
AWFY_DIR := $(CURDIR)/awfy
AWFY_REPO ?= https://github.com/smarr/are-we-fast-yet
AWFY_COMMIT ?= 74306fec151070fd07157cefeacf19e7e0bcdc89

# $(call fetch_pinned,DIR,REPO,COMMIT): a shallow checkout of one commit.
define fetch_pinned
	git init -q $(1)
	cd $(1) && git remote add origin $(2) && \
	  git fetch -q --depth=1 origin $(3) && git checkout -q FETCH_HEAD
endef
# AWFY needs set/subclass_compatible.rb from the source tree, or deltablue dies.
AWFY_RUBYLIB ?= $(HOST_SRC)/lib
PYTHON  ?= python3
PYTHONPATH ?= $(TOP)
# RPython needs a Python 2; Linux distributions now ship pypy2, not python2.
PYTHON2 ?= $(shell command -v python2 || command -v pypy2 || echo python2)
# Target options follow targetrpyyarv.py, e.g. --no-virtual-literals.
RPYYARV_TRANSLATION_FLAGS ?=
RPYTHON ?= $(PYTHON2) $(PYPY)/rpython/bin/rpython
RUBY    ?= $(BUILD)/ruby
# Run benchmark drivers with the same local CRuby build as their child jobs.
# This avoids accidentally selecting a system or rbenv Ruby from PATH.
RUBY_CMD ?= $(RUBY)
CRUBY_CONFIGURE_ARGS ?=
CRUBY_JIT_CONFIGURE_ARGS ?= --enable-yjit --enable-zjit
# rustup's rustc/cargo are often missing from make's PATH.
export PATH := $(HOME)/.cargo/bin:$(PATH)

# A tight malloc limit fires real GCs inside compiled traces; GC_STRESS cannot,
# it escapes the vable and aborts tracing.
GCLIMIT   ?= 16384
GCTIMEOUT ?= 60
# Extra env for every limited run; compactcheck compacts on each major GC.
GCENV ?=
# Where gccheck finds rpyyarv and rpyyarv-jit.
BIN       ?= .

.PHONY: all test test-virtual test-host-callee test-host-effects test-scoped-dispatch test-entry-portal test-fold test-settle test-continuation test-lexical-split microbench awfy bench bench-viz eval eval-test setup setup-gems
.PHONY: bench-bootstrap bench-setup
.PHONY: gccheck gcscripts compactcheck stresscompactcheck timercompactcheck
.PHONY: boxcheck ractorcheck purgecheck coveragecompactcheck hugepagecheck
.PHONY: ae-smoke ae-quick ae-full
.PHONY: build build-cruby build-interp build-jit link clean
.PHONY: pypy-patch host

build: build-cruby build-interp build-jit

build-cruby:
	@command -v rustc >/dev/null 2>&1 || { \
	  echo "error: rustc is required to build CRuby with YJIT/ZJIT"; \
	  echo "install: https://www.rust-lang.org/tools/install"; \
	  exit 1; \
	}
	mkdir -p "$(BUILD)"
	cd "$(BUILD)" && "$(TOP)/configure" --enable-shared \
	  $(CRUBY_JIT_CONFIGURE_ARGS) $(CRUBY_CONFIGURE_ARGS)
	$(MAKE) -C "$(BUILD)"

link: $(SHIM)

# The per-version description of the host CRuby: instruction facts from its
# insns.def, and header constants from its headers.
BASERUBY ?= ruby
host:
	@test -n "$(ARCHDIR)" || { echo "ERROR: build CRuby first"; exit 1; }
	mkdir -p host/$(HOST_TAG)
	touch host/$(HOST_TAG)/__init__.py
	RPYYARV_HOST_SRC=$(HOST_SRC) $(BASERUBY) ../rpyvmgen/generate.rb
	$(CC) -w $(CPPFLAGS) -o host/hostconsts host/hostconsts.c
	host/hostconsts > host/$(HOST_TAG)/consts.py
	rm -f host/hostconsts
	RPYYARV_HOST_SRC=$(HOST_SRC) $(BASERUBY) ../rpyvmgen/verify.rb

boot_gen.h boot_gen.inc: boot/*.py
	RPYYARV_BUILD=$(BUILD) PYTHONPATH=$(PYTHONPATH):$(PYPY) $(PYTHON2) -c 'import rpyyarv.boot'

$(SHIM): boot_shim.c boot_shim.h boot_gen.h boot_gen.inc
	@test -n "$(ARCHDIR)" || { echo "ERROR: build CRuby first (--enable-shared)"; exit 1; }
	@test -n "$(LIBRUBY)" || { \
	  echo "ERROR: $(BUILD) has no shared Ruby library; run 'make build-cruby'"; \
	  exit 1; \
	}
	$(CC) $(CFLAGS) $(CPPFLAGS) $(SHARED) -o $@ boot_shim.c $(LDFLAGS) $(LDLIBS)
	$(call fix_install_name,$@)

test-virtual:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_virtual.py

test-host-callee:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_host_callee.py

test-host-effects:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_host_effects.py
	PYTHONPATH=$(TOP):$(PYPY) $(PYTHON2) test/target_host_effects.py --jit

test-scoped-dispatch:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_scoped_dispatch.py

test-entry-portal:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_entry_portal.py
	PYTHONPATH=$(TOP):$(PYPY) $(PYTHON2) test/target_entry_portal.py --jit

test-fold:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_fold.py

test-settle:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_settle.py
	PYTHONPATH=$(TOP):$(PYPY) $(PYTHON2) test/target_settle.py --jit

# The meta-interpreter half needs python2 and the patched RPython checkout.
test-continuation:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_continuation.py
	PYTHONPATH=$(TOP):$(PYPY) $(PYTHON2) test/target_continuation.py --jit

test-lexical-split:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_lexical_split.py
	PYTHONPATH=$(TOP):$(PYPY) $(PYTHON2) test/target_lexical_split.py --jit

test: $(SHIM) test-virtual test-host-callee test-host-effects test-scoped-dispatch test-entry-portal test-fold test-settle test-continuation test-lexical-split
	RPYYARV_BUILD=$(BUILD) $(PYTHON) test/test_boot_ctypes.py $(SCRIPT)
	RPYYARV_BUILD=$(BUILD) $(PYTHON) test/test_gc_ctypes.py

microbench:
	RPYYARV_BUILD=$(BUILD) RUBYLIB=$(UNINSTALLED_RUBYLIB) $(LIBPATH) $(RUBY_CMD) scripts/microbench.rb $(MICROBENCHFLAGS)

# AWFY steady state. AWFY_RUBYLIB supplies set/subclass_compatible.rb, which
# CRuby 4.0's Set.inherited hook needs before deltablue will load anywhere.
awfy:
	RPYYARV_BUILD=$(BUILD) AWFY_RUBYLIB=$(AWFY_RUBYLIB) RUBYLIB=$(UNINSTALLED_RUBYLIB) \
	  $(LIBPATH) $(RUBY_CMD) scripts/awfy.rb $(AWFYFLAGS)

# Both suites through one driver; RUBY_BENCH points at the ruby-bench checkout.
bench:
	RPYYARV_BUILD=$(BUILD) AWFY_RUBYLIB=$(AWFY_RUBYLIB) RUBY_BENCH=$(RUBY_BENCH) \
	  BENCH_GEMS=$(BENCH_GEMS) RUBYLIB=$(UNINSTALLED_RUBYLIB) \
	  $(LIBPATH) $(RUBY_CMD) scripts/bench.rb $(BENCHFLAGS)

# One entry point for every paper measurement; EVAL names the sub-experiment.
EVAL ?= doctor
eval:
	RPYYARV_BUILD=$(BUILD) AWFY_RUBYLIB=$(AWFY_RUBYLIB) RUBY_BENCH=$(RUBY_BENCH) \
	  BENCH_GEMS=$(BENCH_GEMS) RUBYLIB=$(UNINSTALLED_RUBYLIB) \
	  $(LIBPATH) $(RUBY_CMD) evaluation/run.rb $(EVAL) $(EVALFLAGS)

eval-test:
	RPYYARV_BUILD=$(BUILD) RUBYLIB=$(UNINSTALLED_RUBYLIB) $(LIBPATH) \
	  $(RUBY_CMD) evaluation/test_run.rb

# Artifact evaluation: campaign.sh steps on evaluation/ae.rb's subsets, then
# the claim checker. evaluation/README.org lists what each level shows.
AE_STEPS_smoke = ae-sanity ae-gccheck ae-compact crossing ae-performance
AE_STEPS_quick = ae-sanity ae-gc nursery crossing ae-coverage ae-performance \
                 ae-mechanisms ae-memory ae-delegation ae-nohook ae-ablate \
                 ae-stress specstress
AE_GATE_smoke = 0
AE_GATE_quick = 600
# Add --suite core for RQ1's core numbers (about 6 min more per stress).
AE_SPEC_SUITES ?= --suite language
ae-smoke ae-quick:
	d=$(CURDIR)/evaluation/results/$@-`date -u +%Y%m%dT%H%M%SZ`; \
	 CAMPAIGN_DIR=$$d AE_LEVEL=$(@:ae-%=%) STEPS="$(AE_STEPS_$(@:ae-%=%))" \
	   GATE_TIMEOUT=$(AE_GATE_$(@:ae-%=%)) WATCHDOG_SECS=600 \
	   SPEC_SUITES="$(AE_SPEC_SUITES)" evaluation/campaign.sh; \
	 ruby --disable-gems evaluation/ae.rb check $(@:ae-%=%) $$d

ae-full:
	d=$(CURDIR)/evaluation/results/campaign-`date -u +%Y%m%dT%H%M%SZ`; \
	 CAMPAIGN_DIR=$$d evaluation/campaign.sh; \
	 ruby --disable-gems evaluation/ae.rb check full $$d

# JSONL history from bench.rb, plotted separately from the worker.
bench-viz:
	$(RUBY_CMD) scripts/bench_viz.rb $(VIZFLAGS)

$(RUBY_BENCH):
	$(call fetch_pinned,$@,$(RUBY_BENCH_REPO),$(RUBY_BENCH_COMMIT))

$(AWFY_DIR):
	$(call fetch_pinned,$@,$(AWFY_REPO),$(AWFY_COMMIT))
	cd $@ && git apply $(CURDIR)/scripts/awfy-som-set.patch

# Each benchmark's Gemfile.lock, installed by the CRuby under test into
# $(BENCH_GEMS), so another machine resolves the same versions. The installer
# bootstraps CRuby automatically if Psych cannot load.
BENCH_GEMS ?= $(CURDIR)/.bench-gems
setup-gems: | $(RUBY_BENCH)
	RPYYARV_BUILD=$(BUILD) RUBY_BENCH=$(RUBY_BENCH) BENCH_GEMS=$(BENCH_GEMS) \
	  CRUBY_CONFIGURE_ARGS='$(CRUBY_CONFIGURE_ARGS)' \
	  scripts/bench-setup $(BENCH)

setup: setup-gems | $(AWFY_DIR)
	RPYYARV_BUILD=$(BUILD) BENCH_GEMS=$(BENCH_GEMS) RUBYLIB=$(UNINSTALLED_RUBYLIB) \
	  $(LIBPATH) $(RUBY_CMD) scripts/setup.rb

# Compatibility names. setup-gems already bootstraps CRuby when necessary.
bench-setup bench-bootstrap: setup-gems

# The GC check suite; gcscripts lists it for evaluation/gcfreq.rb.
GCSCRIPTS = benchmark/*.rb test/exceptions.rb test/coverage.rb \
            test/requires.rb test/trampoline.rb test/definesmethod.rb \
            test/nonlocal_return.rb test/attrs.rb test/fastops.rb \
            test/floats.rb test/ivars.rb test/classivar.rb test/benchpaths.rb \
            test/aset.rb test/consts.rb test/arynew.rb test/pairminmax.rb \
            test/host_storage.rb test/literal_proxy.rb test/literal_reads.rb \
            test/local_projection.rb test/multiple_reads.rb test/scalar_reads.rb \
            test/guard_resume.rb test/host_leaf.rb test/host_calls.rb test/pinned_names.rb test/recursion.rb \
            test/intabs.rb test/intbits.rb test/mixins.rb test/floatops.rb \
            test/equality.rb test/nulstr.rb test/opcodes4.rb \
            test/moduledefs.rb test/kwargs.rb test/strops.rb test/splatargs.rb \
            test/pushtoarray.rb test/modulefunction.rb test/regexpmatch.rb \
            test/regexbackref.rb test/sendblock.rb test/crefconsts.rb \
            test/respondto.rb test/fastsends.rb test/supercruby.rb \
            test/supersplat.rb test/gvaralias.rb test/expandsplat.rb \
            test/faststr.rb test/fastfmt.rb test/fastctx.rb test/scanner.rb \
            test/instanceeval.rb test/enumerators.rb test/loopiter.rb \
            test/classvars.rb test/scopedclass.rb test/trampolinekw.rb \
            test/moduleattrs.rb test/once.rb test/ranges.rb test/hasharef.rb \
            test/symhash.rb \
            test/kindof.rb test/redefcache.rb test/lambdas.rb test/objops.rb \
            test/aliasnest.rb test/enumops.rb test/defaultgems.rb \
            test/modevalproc.rb test/strevallocals.rb test/refinements.rb \
            test/refinements_shared.rb \
            test/superblock.rb test/bmethod.rb test/visibility.rb \
            test/fiberblock.rb test/fibercycle.rb test/compaction.rb \
            test/invalmatrix.rb test/allocfast.rb test/strwire.rb \
            test/evalcref.rb test/superchain.rb test/blockself.rb \
            test/fcallproc.rb test/splatkw.rb test/r2kwargs.rb test/fwdargs.rb \
            test/delegators.rb test/bmethodblockarg.rb test/throwacross.rb \
            test/procrecycle.rb test/aryslice.rb test/intstep.rb \
            test/classnewblock.rb test/constpath.rb test/bighash.rb \
            test/rangeinc.rb test/intpow.rb test/structnew.rb \
            test/parameters.rb test/protected.rb test/rangeeach.rb \
            test/foreignbreak.rb test/callback_guards.rb test/receiver_guards.rb test/bridge_facts.rb test/shared_target.rb test/symblock.rb test/pubsend.rb \
            test/shared_continuation.rb \
            test/aliasinherit.rb test/bmethodreturn.rb test/bmethodcref.rb \
            test/bindinglocals.rb test/makeshareable.rb test/coreops.rb \
            test/threadmark.rb test/superdup.rb test/redefinealias.rb \
            test/errinfokeep.rb test/hashmerge.rb test/proccallblock.rb \
            test/bmethodkw.rb test/emptykwsplat.rb test/delegatemm.rb \
            test/nestedrescue.rb test/errinfoprobe.rb test/bmethodkwreturn.rb \
            test/definedgvar.rb test/blockraise.rb test/defmethodsuper.rb \
            test/includelate.rb test/threads.rb test/worker.rb test/callback_cache.rb test/methodintro.rb \
            test/stalebh.rb test/singletongc.rb test/purgegc.rb \
            test/procdup.rb test/procdupcref.rb test/cfunc_direct.rb test/crossing_redefine.rb \
            test/settledframes.rb test/blockargroots.rb \
            test/strconcat.rb test/floatsum.rb test/newarray_minmax.rb \
            test/heap_growth_fork.rb \
            $(HOST_SRC)/benchmark/app_*.rb $(HOST_SRC)/benchmark/so_*.rb

gcscripts:
	@echo $(GCSCRIPTS)

# Compare stdout of both rpyyarv binaries against CRuby under a tight GC limit.
gccheck:
	@export $(LIBPATH); \
	 export RPYYARV_BUILD=$(BUILD) RUBYLIB=$(UNINSTALLED_RUBYLIB); \
	 lim() { env $(GCENV) RUBY_GC_MALLOC_LIMIT=$(GCLIMIT) perl -e 'alarm shift; exec @ARGV' $(GCTIMEOUT) "$$@" 2>/dev/null; }; \
	 nolim() { ( perl -e 'alarm shift; exec @ARGV' $(GCTIMEOUT) "$$@" >/dev/null 2>&1 ) 2>/dev/null; }; \
	 ok=0; skipped=0; failed=0; \
	 for s in $(GCSCRIPTS); do \
	   n=`basename $$s`; \
	   case $$s in test/*) \
	     if $(BIN)/rpyyarv $$s 2>&1 >/dev/null | grep -q 'running under CRuby instead'; then \
	       echo "FAIL  $$n DELEGATED to cruby, so it compares cruby against cruby"; \
	       failed=`expr $$failed + 1`; continue; \
	     fi;; \
	   esac; \
	   jo=`lim $(BIN)/rpyyarv-jit $$s`; jrc=$$?; \
	   io=`lim $(BIN)/rpyyarv $$s`; irc=$$?; \
	   jpre=0; ipre=0; \
	   [ $$jrc -eq 0 ] || { nolim $(BIN)/rpyyarv-jit $$s || jpre=1; }; \
	   [ $$irc -eq 0 ] || { nolim $(BIN)/rpyyarv $$s || ipre=1; }; \
	   if [ $$jrc -ne 0 ] && [ $$irc -ne 0 ] && [ $$jpre -eq 1 ] && [ $$ipre -eq 1 ]; then \
	     echo "SKIP  $$n (does not run without the GC limit either)"; \
	     skipped=`expr $$skipped + 1`; continue; \
	   fi; \
	   co=`lim $(RUBY) --disable-gems $$s`; crc=$$?; \
	   if [ $$crc -ne 0 ]; then \
	     echo "SKIP  $$n (cruby reference exits $$crc)"; \
	     skipped=`expr $$skipped + 1`; continue; \
	   fi; \
	   bad=0; \
	   for e in jit interp; do \
	     if [ $$e = jit ]; then rc=$$jrc; out=$$jo; pre=$$jpre; else rc=$$irc; out=$$io; pre=$$ipre; fi; \
	     if [ $$rc -ne 0 ]; then \
	       if [ $$pre -eq 1 ]; then echo "  skip  $$n rpyyarv-$$e (pre-existing, not GC)"; \
	       else echo "FAIL  $$n rpyyarv-$$e CRASHED under GC limit (exit $$rc)"; bad=1; fi; \
	     elif [ "$$out" != "$$co" ]; then \
	       echo "FAIL  $$n rpyyarv-$$e OUTPUT MISMATCH vs cruby"; bad=1; \
	     fi; \
	   done; \
	   if [ $$bad -eq 1 ]; then failed=`expr $$failed + 1`; \
	   else echo "ok    $$n"; ok=`expr $$ok + 1`; fi; \
	 done; \
	 echo; echo "gccheck: $$ok ok, $$skipped skipped, $$failed failed (RUBY_GC_MALLOC_LIMIT=$(GCLIMIT))"; \
	 [ $$failed -eq 0 ] || { echo "GCCHECK FAILED"; exit 1; }

# gccheck with GC.auto_compact on and every GC a major one.
compactcheck:
	$(MAKE) gccheck GCENV='RUBYOPT=-r$(CURDIR)/test/autocompact.rb \
	  RUBY_GC_HEAP_OLDOBJECT_LIMIT_FACTOR=0.01'

# gccheck with GC.compact at one in 4096 rpyyarv dispatches.
stresscompactcheck:
	$(MAKE) gccheck GCENV='RPYYARV_GC_STRESS=compact \
	  RPYYARV_GC_STRESS_EVERY=4096'

# Formatting coverage after compaction must still be able to name the
# refinement module that invalidated the host method cache during require.
coveragecompactcheck:
	$(MAKE) gccheck GCENV='RPYYARV_COVERAGE=1 RPYYARV_GC_STRESS=compact' \
	  GCSCRIPTS=test/host_calls.rb

# gccheck with every GC a major one and an RPython minor GC in each purge.
purgecheck:
	$(MAKE) gccheck GCENV='RPYYARV_GC_STRESS=purge \
	  RUBY_GC_HEAP_OLDOBJECT_LIMIT_FACTOR=0.01'

# gccheck with a timer thread running verify_compaction_references.
timercompactcheck:
	$(MAKE) gccheck GCENV='RUBYOPT=-r$(CURDIR)/test/compact_prelude.rb'

boxcheck:
	$(MAKE) gccheck GCENV='RUBY_BOX=1' GCSCRIPTS=test/box_reads.rb

ractorcheck:
	@export $(LIBPATH); \
	 export RPYYARV_BUILD=$(BUILD) RUBYLIB=$(UNINSTALLED_RUBYLIB); \
	 co=`$(RUBY) --disable-gems test/ractors.rb`; \
	 io=`$(BIN)/rpyyarv test/ractors.rb`; \
	 jo=`$(BIN)/rpyyarv-jit test/ractors.rb`; \
	 [ "$$io" = "$$co" ] && [ "$$jo" = "$$co" ] && echo "ok ractors"

hugepagecheck:
	@export $(LIBPATH); \
	 export RPYYARV_BUILD=$(BUILD) RUBYLIB=$(UNINSTALLED_RUBYLIB); \
	 for e in rpyyarv rpyyarv-jit; do for h in 0 1; do \
	   echo "$$e RPYYARV_HUGE_PAGES=$$h"; \
	   RPYYARV_HUGE_PAGES=$$h $(BIN)/$$e test/huge_pages.rb || exit 1; \
	 done; done

build-interp: pypy-patch
	RPYYARV_BUILD=$(BUILD) PYTHONPATH=$(PYTHONPATH) $(RPYTHON) --output=rpyyarv targetrpyyarv.py $(RPYYARV_TRANSLATION_FLAGS)
	$(call fix_install_name,rpyyarv)

build-jit: pypy-patch
	RPYYARV_BUILD=$(BUILD) PYTHONPATH=$(PYTHONPATH) $(RPYTHON) -Ojit --output=rpyyarv-jit targetrpyyarv.py $(RPYYARV_TRANSLATION_FLAGS)
	$(call fix_install_name,rpyyarv-jit)

# Clone does not re-run once ./pypy exists; apply any patch that is still
# missing. PYPY_PATCH_SKIP=0002 (a patch file's number prefix) leaves that
# one file unapplied, for a reproducible no-patch ablation build.
pypy-patch: | $(PYPY)
	@want=`(echo "skip=$(PYPY_PATCH_SKIP)"; for p in $(CURDIR)/pypy-patches/*.patch; do \
	  [ -z "$(PYPY_PATCH_SKIP)" ] || case "$$(basename $$p)" in \
	    $(PYPY_PATCH_SKIP)*) continue;; \
	  esac; \
	  sha256sum "$$p"; \
	done) | sha256sum`; \
	if [ -f "$(PYPY)/.rpyyarv-patches-stamp" ] && [ "$$(cat "$(PYPY)/.rpyyarv-patches-stamp")" = "$$want" ]; then \
	  exit 0; \
	fi; \
	(cd $(PYPY) && git checkout -- . && git clean -fd) >/dev/null 2>&1; \
	for p in $(CURDIR)/pypy-patches/*.patch; do \
	  [ -z "$(PYPY_PATCH_SKIP)" ] || case "$$(basename $$p)" in \
	    $(PYPY_PATCH_SKIP)*) continue;; \
	  esac; \
	  (cd $(PYPY) && git apply "$$p") || exit 1; \
	done; \
	printf '%s\n' "$$want" > "$(PYPY)/.rpyyarv-patches-stamp"

$(PYPY):
	$(call fetch_pinned,$@,$(PYPY_REPO),$(PYPY_COMMIT))

clean:
	rm -f $(PROBE) $(SHIM) boot_gen.h boot_gen.inc rpyyarv rpyyarv-jit
	rm -rf $(PROBE).dSYM $(SHIM).dSYM *.pyc

test-site-resolution:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_site_resolution.py

test: test-site-resolution

GCSCRIPTS += test/super_entry.rb test/cvar_holder.rb test/block_entry.rb test/cvar_ractor.rb

# Blocks entered from host iterators (host_entry.org).
GCSCRIPTS += test/host_block_entry.rb

GCSCRIPTS += test/array_sum_infinity.rb

# Blocks lent to a host method by super (host_entry.org).
GCSCRIPTS += test/super_lent.rb

test-specialization:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_specialization.py

test: test-specialization

test-memo:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_memo.py

test: test-memo

GCSCRIPTS += test/memo_class_churn.rb

GCSCRIPTS += test/megamorphic_send.rb

test-operators:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_operators.py
	PYTHONPATH=$(TOP):$(PYPY) $(PYTHON2) test/target_operators.py --jit

test: test-operators

test-call-pipeline:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_call_pipeline.py
	PYTHONPATH=$(TOP):$(PYPY) $(PYTHON2) test/target_call_pipeline.py --jit

test: test-call-pipeline

test-host-crossing:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_host_crossing.py
	PYTHONPATH=$(TOP):$(PYPY) $(PYTHON2) test/target_host_crossing.py --jit

test: test-host-crossing

GCSCRIPTS += test/host_crossing.rb test/host_crossing_refine.rb test/host_crossing_block.rb test/alloc_resolution.rb

test-residency:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_residency.py
	PYTHONPATH=$(TOP):$(PYPY) $(PYTHON2) test/target_residency.py --jit

test: test-residency

GCSCRIPTS += test/residency.rb
GCSCRIPTS += test/leaf_builtins.rb
GCSCRIPTS += test/host_protocol.rb
GCSCRIPTS += test/site_cases.rb

test-site-cases:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_site_cases.py
	PYTHONPATH=$(TOP):$(PYPY) $(PYTHON2) test/target_site_cases.py --jit

test: test-site-cases

test-packed:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_packed.py
	PYTHONPATH=$(TOP):$(PYPY) $(PYTHON2) test/target_packed.py --jit

test: test-packed

GCSCRIPTS += test/owned_callback.rb test/owned_callback_roots.rb

test-arg-window:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_arg_window.py
	PYTHONPATH=$(TOP):$(PYPY) $(PYTHON2) test/target_arg_window.py --jit

test: test-arg-window

GCSCRIPTS += test/forward_window.rb

GCSCRIPTS += test/ivarfacts.rb

test-leaf-callee:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_leaf_callee.py
	PYTHONPATH=$(TOP):$(PYPY) $(PYTHON2) test/target_leaf_callee.py --jit

test: test-leaf-callee

GCSCRIPTS += test/leaf_callee.rb test/leaf_callee_refine.rb

test-cursor-iteration:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_cursor_iteration.py
	PYTHONPATH=$(TOP):$(PYPY) $(PYTHON2) test/target_cursor_iteration.py --jit

test: test-cursor-iteration

GCSCRIPTS += test/hash_cursor.rb test/hash_cursor_roots.rb

GCSCRIPTS += test/hash_transform_keys_bang.rb test/hash_transform_keys_roots.rb

test-tail-callback:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_tail_callback.py
	PYTHONPATH=$(TOP):$(PYPY) $(PYTHON2) test/target_tail_callback.py --jit

test: test-tail-callback

GCSCRIPTS += test/hash_default_proc.rb test/hash_default_proc_roots.rb
GCSCRIPTS += test/basic_definition.rb test/regexp_deadline.rb

GCSCRIPTS += test/define_method_visibility.rb
GCSCRIPTS += test/hash_key_probe.rb
GCSCRIPTS += test/bmethod_host_block.rb
GCSCRIPTS += test/eval_locals.rb
GCSCRIPTS += test/dynamic_names.rb
GCSCRIPTS += test/unrooted_names.rb

test-frame-elision:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_frame_elision.py
	PYTHONPATH=$(TOP):$(PYPY) $(PYTHON2) test/target_frame_elision.py --jit

test: test-frame-elision

GCSCRIPTS += test/weak_class_yield.rb test/strconcat_encodings.rb \
  test/cached_ec_fibers.rb test/cached_ec_scheduler.rb \
  test/elided_frame_roots.rb test/lexical_split_refine.rb \
  test/perm_root_churn.rb

GCSCRIPTS += test/undefs.rb test/undef_ancestry.rb test/failed_defs.rb
GCSCRIPTS += test/shared_bodies.rb
GCSCRIPTS += test/shown_methods.rb test/core_replaced.rb test/respond_unnamed.rb

test-settled-walk:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_settled_walk.py

test: test-settled-walk

GCSCRIPTS += test/settled_roots.rb

GCSCRIPTS += test/reexports.rb test/dispatch_fuzz.rb test/elided_owner_fill.rb

test-too-long-callee:
	cd $(PYPY) && $(PYTHON2) pytest.py -q -k callee \
	  rpython/jit/metainterp/test/test_tracelimit.py

test: test-too-long-callee

GCSCRIPTS += test/require_host.rb test/require_index.rb test/loader_children.rb
GCSCRIPTS += test/require_thread.rb
GCSCRIPTS += test/entry_portal.rb

GCSCRIPTS += test/iseq_roots.rb

GCSCRIPTS += test/definition_homes.rb

test-visibility:
	PYTHONPATH=$(TOP) $(PYTHON) test/target_visibility.py
	PYTHONPATH=$(TOP):$(PYPY) $(PYTHON2) test/target_visibility.py --jit

test: test-visibility

GCSCRIPTS += test/visibility_matrix.rb test/visibility_changes.rb
GCSCRIPTS += test/attr_fill_once.rb test/scope_not_namespace.rb \
  test/refused_patterns.rb
GCSCRIPTS += test/visibility_refined.rb

GCSCRIPTS += test/exit_array_size.rb test/exit_break_through.rb test/exit_chilled_string.rb \
  test/exit_defined.rb test/exit_hash_keys.rb test/exit_jumps.rb \
  test/exit_fiber_kill.rb test/exit_match_signal.rb
GCSCRIPTS += test/handle_proc.rb test/handle_proc_refined.rb
GCSCRIPTS += test/handle_proc_retention.rb

GCSCRIPTS += test/jump_cleanup.rb test/jump_target_gone.rb

GCSCRIPTS += test/shape_changes.rb test/fixnum_limits.rb test/known_kinds.rb
