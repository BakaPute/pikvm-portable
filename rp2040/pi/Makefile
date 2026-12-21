CC ?= cc
CFLAGS ?= -O2
CPPFLAGS += -D_GNU_SOURCE -I../common
CFLAGS += -std=c11 -Wall -Wextra -Werror
SOURCES = bridge.c telemetry.c ../common/wire.c ../common/control.c

pikvm-rp2040: $(SOURCES) telemetry.h ../common/wire.h ../common/control.h
	$(CC) $(CPPFLAGS) $(CFLAGS) $(LDFLAGS) -o $@ $(SOURCES)

pikvm-v34: v34.c telemetry.c telemetry.h ../common/wire.c
	$(CC) $(CPPFLAGS) $(CFLAGS) $(LDFLAGS) -o $@ v34.c telemetry.c ../common/wire.c

.PHONY: clean
clean:
	rm -f pikvm-rp2040 pikvm-v34
