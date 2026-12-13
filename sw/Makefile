# Host build: functional test + rough timing. The Zynq build is done in Vitis (see README).
CC      ?= gcc
CFLAGS  ?= -O2 -Wall -Wextra -std=c99
INC      = -Iinclude -Itest
SRC      = src/gf2m_sw.c src/ecc_ladder.c test/ecc_selftest.c test/ecc_bench.c test/main_host.c

all: ecc_host
ecc_host: $(SRC) include/*.h test/*.h
	$(CC) $(CFLAGS) -D_POSIX_C_SOURCE=200112L $(INC) $(SRC) -o $@
test: ecc_host
	./ecc_host
clean:
	rm -f ecc_host
.PHONY: all test clean
