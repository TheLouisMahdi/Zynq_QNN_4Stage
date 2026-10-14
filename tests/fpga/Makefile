CXX ?= g++
CXXFLAGS ?= -O2 -std=c++17 -Wall -Wextra -Werror -Wno-unknown-pragmas
OUT_DIR = ../../../artifacts/bin
EXE =
ifeq ($(OS),Windows_NT)
EXE = .exe
endif
TEST_BIN = $(OUT_DIR)/stage3_test$(EXE)

.PHONY: all test clean
all: $(TEST_BIN)

$(OUT_DIR):
	mkdir -p $(OUT_DIR)

$(TEST_BIN): test_core.cpp ../hls/qnn_core.cpp ../hls/qnn_core.hpp | $(OUT_DIR)
	$(CXX) $(CXXFLAGS) -DQNN_PAR_MAC=8 -I../hls test_core.cpp ../hls/qnn_core.cpp -o $@

test: $(TEST_BIN)
	$(TEST_BIN) vectors

clean:
	rm -f $(TEST_BIN)
