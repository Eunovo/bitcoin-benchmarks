#!/bin/bash

# Bitcoin Core Hyperfine Benchmark Script
# Tests loadtxoutset performance across commits and cache sizes

set -e

COMMITS=("master" "956a6b4")
CACHE_SIZES=(450 900 1800 9000 36000)
SNAPSHOT_PATH="$HOME/.local/state/benchkit/snapshots/mainnet-880000.dat"
RESULTS_DIR="benchmark_results_$(date +%Y%m%d_%H%M%S)"
DATA_DIR="../demo"

# Check if snapshot exists
if [[ ! -f "$SNAPSHOT_PATH" ]]; then
    echo "Error: Snapshot file not found at $SNAPSHOT_PATH"
    exit 1
fi

# Create results directory
mkdir -p "$RESULTS_DIR"

# Function to cleanup previous runs
cleanup() {
    echo "Cleaning up..."
    if pgrep -f "bitcoind.*demo" > /dev/null; then
        build/bin/bitcoin-cli -datadir="$DATA_DIR" stop 2>/dev/null || true
        sleep 5
        pkill -f "bitcoind.*demo" 2>/dev/null || true
    fi
    rm -rf "$DATA_DIR"
}

# Function to setup for a specific commit and cache size
setup_benchmark() {
    local commit=$1
    local cache_size=$2
    
    echo "Setting up benchmark for commit $commit with cache size $cache_size MB"
    
    # Cleanup any previous state
    cleanup
    
    # Checkout commit
    git checkout "$commit"
    
    # Create demo directory
    mkdir -p "$DATA_DIR"
    
    # Build Bitcoin Core
    echo "Building Bitcoin Core..."
    cmake -B build -DCMAKE_BUILD_TYPE=Release
    cmake --build build -j 6
    
    # Initialize blockchain with genesis block
    echo "Initializing blockchain..."
    build/bin/bitcoind -datadir="$DATA_DIR" -stopatheight=1
    
    # Start bitcoind in background with specified cache size
    echo "Starting bitcoind with cache size $cache_size MB..."
    build/bin/bitcoind -datadir="$DATA_DIR" -blocksonly=1 -connect=0 -dbcache="$cache_size" -daemon
    
    # Wait for bitcoind to be ready
    echo "Waiting for bitcoind to be ready..."
    for i in {1..30}; do
        if build/bin/bitcoin-cli -datadir="$DATA_DIR" getblockchaininfo >/dev/null 2>&1; then
            echo "bitcoind is ready"
            break
        fi
        sleep 2
        if [[ $i -eq 30 ]]; then
            echo "Error: bitcoind failed to start within timeout"
            exit 1
        fi
    done
    
    # Clear debug log
    > "$DATA_DIR/debug.log"
}

main() {
    echo "Starting Bitcoin Core loadtxoutset benchmark"
    echo "Commits: ${COMMITS[*]}"
    echo "Cache sizes: ${CACHE_SIZES[*]} MB"
    echo "Results will be saved in: $RESULTS_DIR"
    
    # Run benchmarks for each commit and cache size combination
    for commit in "${COMMITS[@]}"; do
        for cache_size in "${CACHE_SIZES[@]}"; do
            echo "========================================="
            echo "Benchmarking $commit with ${cache_size}MB cache"
            echo "========================================="
            
            # Setup for this configuration
            setup_benchmark "$commit" "$cache_size"
            
            # Run hyperfine benchmark
            hyperfine \
                --runs 1 \
                --export-json "$RESULTS_DIR/${commit}_${cache_size}MB_hyperfine.json" \
                --export-csv "$RESULTS_DIR/${commit}_${cache_size}MB_hyperfine.csv" \
                --command-name "${commit}_${cache_size}MB" \
                "build/bin/bitcoin-cli -datadir='$DATA_DIR' -rpcclienttimeout=0 loadtxoutset '$SNAPSHOT_PATH' && grep 'FlushSnapshotToDisk: completed' '$DATA_DIR/debug.log' > '$RESULTS_DIR/${commit}_${cache_size}MB_flush_timing.log'"
            
            # Cleanup after this configuration
            cleanup
        done
    done
    
    echo "Benchmark completed. Results saved in $RESULTS_DIR"
    echo "Summary files:"
    ls -la "$RESULTS_DIR"
}

# Run the benchmark
main
