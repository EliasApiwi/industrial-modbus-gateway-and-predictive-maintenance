CXX ?= g++
CXXFLAGS ?= -std=c++17 -O2 -Wall -Wextra -Wpedantic -Werror -Isrc/core
SRC := $(wildcard src/core/*.cpp)
TEST_SRC := test/host_test.cpp

all: test

build/host_test: $(SRC) $(TEST_SRC) $(wildcard src/core/*.h)
	@mkdir -p build
	$(CXX) $(CXXFLAGS) $(SRC) $(TEST_SRC) -o $@

test: build/host_test
	./build/host_test

clean:
	rm -rf build

.PHONY: all test clean
