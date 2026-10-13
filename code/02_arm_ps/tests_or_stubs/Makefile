CC ?= cc
CFLAGS ?= -std=c11 -O2 -Wall -Wextra -Werror
CFLAGS += -DZQNN_ACCEL_STUB=1 -DZQNN_HOST_TEST=1 -I../include
LDLIBS += -lm
SRC = ../src/network_protocol.c ../src/accelerator_runtime.c ../src/temporal.c ../src/main.c test_stage2.c
OUT_DIR = ../../../artifacts/bin
EXE =
ifeq ($(OS),Windows_NT)
EXE = .exe
endif
TEST_BIN = $(OUT_DIR)/stage2_test$(EXE)
SERVER_BIN = $(OUT_DIR)/stage2_server$(EXE)

.PHONY: all test interop clean
all: $(TEST_BIN) $(SERVER_BIN)

$(OUT_DIR):
	mkdir -p $(OUT_DIR)

$(TEST_BIN): $(SRC) | $(OUT_DIR)
	$(CC) $(CFLAGS) $(SRC) -o $@ $(LDLIBS)

$(SERVER_BIN): ../src/network_protocol.c ../src/accelerator_runtime.c ../src/temporal.c ../src/main.c stage2_server.c | $(OUT_DIR)
	$(CC) $(CFLAGS) $^ -o $@ $(LDLIBS)

interop: $(SERVER_BIN)
	python3 test_stage1_interop.py

test: $(TEST_BIN) $(SERVER_BIN)
	$(TEST_BIN)
	python3 test_stage1_interop.py

clean:
	rm -f $(TEST_BIN) $(SERVER_BIN)
