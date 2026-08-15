# Two builds of the same code. The comparison is the point: if hard and soft
# float come out similar, the FPU is not being used and the hard-float number
# is not what it claims to be.
#
#   make            both builds
#   make run-hard   program, run and read the hard-float result
#   make run-soft   the same for soft float
#   make erase      recovery
#
# Programming and reading happen in one OpenOCD session, inside
# read_results.py. Splitting them means reconnecting to a target already
# running at 170 MHz, which the ST-LINK/V3 cannot reset in hla_swd mode.

CC      := arm-none-eabi-gcc
SZ      := arm-none-eabi-size

FW      := ../firmware
COMMON  := -mcpu=cortex-m4 -mthumb -std=c11 -Os -g3 \
           -Wall -Wextra -ffunction-sections -fdata-sections \
           -I$(FW)/include -I. \
           -nostartfiles -T stm32g474.ld -Wl,--gc-sections
HARD    := -mfpu=fpv4-sp-d16 -mfloat-abi=hard
SOFT    := -mfloat-abi=soft

SRC     := bench.c $(FW)/src/control.c
SPEED   := 480

.PHONY: all clean run-hard run-soft erase

all: bench_hard.elf bench_soft.elf

bench_hard.elf: $(SRC) stm32g474.ld
	$(CC) $(COMMON) $(HARD) $(SRC) -lm -o $@
	@$(SZ) $@

bench_soft.elf: $(SRC) stm32g474.ld
	$(CC) $(COMMON) $(SOFT) $(SRC) -lm -o $@
	@$(SZ) $@

run-hard: bench_hard.elf
	python3 read_results.py bench_hard.elf

run-soft: bench_soft.elf
	python3 read_results.py bench_soft.elf

erase:
	openocd -f interface/stlink.cfg -f target/stm32g4x.cfg \
	  -c "adapter speed $(SPEED)" \
	  -c "init; halt; stm32l4x mass_erase 0; shutdown"

clean:
	rm -f *.elf *.bin
