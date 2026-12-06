# Host builds only. The board target is in Makefile.board. Everything below
# compiles for the PC, for the HITL and the unit tests.
#
#   make          build the HITL binary
#   make test     run every C test
#   make clean

CC      := gcc
CFLAGS  := -std=c11 -Wall -Wextra -Iinclude
LDLIBS  := -lm

HITL_BIN ?= $(or $(PDU_HITL_BIN),/tmp/pdu_hitl)
HITL_SRC := src/main.c src/control.c src/mppt.c src/supervisor.c \
            src/hal/hal_hitl.c

TESTS := control mppt supervisor

.PHONY: all hitl test clean $(addprefix test-,$(TESTS))

all: hitl

hitl: $(HITL_BIN)

$(HITL_BIN): $(HITL_SRC) $(wildcard include/*.h)
	$(CC) $(CFLAGS) $(HITL_SRC) $(LDLIBS) -o $@
	@echo "built $@"

# Each test links exactly one module, so that a passing test cannot depend
# on code it does not name.
$(addprefix test-,$(TESTS)): test-%: test/test_%.c src/%.c $(wildcard include/*.h)
	@$(CC) $(CFLAGS) test/test_$*.c src/$*.c $(LDLIBS) -o /tmp/t_$*
	@/tmp/t_$*

test: $(addprefix test-,$(TESTS))

clean:
	rm -f $(HITL_BIN) $(addprefix /tmp/t_,$(TESTS))
