#!/usr/bin/env python3

import json
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import glob
import re
from pathlib import Path

def parse_data_size(filename):
    """Extract dbcache from filename (e.g., '450MB' from 'master_450MB_hyperfine.json')"""
    match = re.search(r'(\d+)MB', filename)
    return int(match.group(1)) if match else 0

def load_hyperfine_data():
    """Load all hyperfine JSON files and comibine into a DataFrame"""
    data = []
    
    json_files = glob.glob('*_hyperfine.json')
    
    for file in json_files:
        with open(file, 'r') as f:
            content = json.load(f)
        
        # Extract version and dbcache from filename
        if 'master' in file:
            version = 'master'
        elif '956a6b4' in file:
            version = '956a6b4'
        else:
            continue
            
        data_size = parse_data_size(file)
        
        # Extract performance metrics
        result = content['results'][0]
        
        data.append({
            'version': version,
            'data_size_mib': data_size,
            'mean_time': result['mean'],
            'median_time': result['median'],
            'min_time': result['min'],
            'max_time': result['max'],
            'user_cpu': result['user'],
            'system_cpu': result['system']
        })
    
    return pd.DataFrame(data)

def analyze_flush_logs():
    """Analyze FlushSnapshotToDisk timing logs"""
    flush_data = []
    
    log_files = glob.glob('*_flush_timing.log')
    
    for file in log_files:
        if 'master' in file:
            version = 'master'
        elif '956a6b4' in file:
            version = '956a6b4'
        else:
            continue
            
        data_size = parse_data_size(file)
        
        with open(file, 'r') as f:
            lines = f.readlines()
        
        flush_times = []
        for line in lines:
            if 'FlushSnapshotToDisk: completed' in line:
                # Extract timing (e.g., "2455.47ms")
                match = re.search(r'\((\d+\.\d+)ms\)', line)
                if match:
                    flush_times.append(float(match.group(1)))
        
        if flush_times:
            flush_data.append({
                'version': version,
                'data_size_mib': data_size,
                'avg_flush_time': sum(flush_times) / len(flush_times),
                'max_flush_time': max(flush_times),
                'min_flush_time': min(flush_times),
                'flush_count': len(flush_times)
            })
    
    return pd.DataFrame(flush_data)

def create_plots():
    """Generate comparison plots"""
    # Load data
    hyperfine_df = load_hyperfine_data()
    flush_df = analyze_flush_logs()
    
    # Set up the plotting style
    plt.style.use('seaborn-v0_8')
    fig, axes = plt.subplots(2, 2, figsize=(15, 12))
    fig.suptitle('Performance Comparison: master vs 956a6b4', fontsize=16, fontweight='bold')
    
    # Plot 1: Mean execution time comparison
    ax1 = axes[0, 0]
    hyperfine_pivot = hyperfine_df.pivot(index='data_size_mib', columns='version', values='mean_time')
    hyperfine_pivot.plot(kind='bar', ax=ax1, color=['#2E86AB', '#A23B72'])
    ax1.set_title('Mean Execution Time by dbcache', fontweight='bold')
    ax1.set_xlabel('dbcache (MiB)')
    ax1.set_ylabel('Execution Time (seconds)')
    ax1.legend(title='Version')
    ax1.tick_params(axis='x', rotation=45)
    
    # Plot 2: CPU usage comparison
    ax2 = axes[0, 1]
    hyperfine_df['total_cpu'] = hyperfine_df['user_cpu'] + hyperfine_df['system_cpu']
    cpu_pivot = hyperfine_df.pivot(index='data_size_mib', columns='version', values='total_cpu')
    cpu_pivot.plot(kind='bar', ax=ax2, color=['#2E86AB', '#A23B72'])
    ax2.set_title('Total CPU Usage by dbcache', fontweight='bold')
    ax2.set_xlabel('dbcache (MiB)')
    ax2.set_ylabel('CPU Time (seconds)')
    ax2.legend(title='Version')
    ax2.tick_params(axis='x', rotation=45)
    
    # Plot 3: Average flush time comparison
    ax3 = axes[1, 0]
    flush_pivot = flush_df.pivot(index='data_size_mib', columns='version', values='avg_flush_time')
    flush_pivot.plot(kind='bar', ax=ax3, color=['#2E86AB', '#A23B72'])
    ax3.set_title('Average FlushSnapshotToDisk Time', fontweight='bold')
    ax3.set_xlabel('dbcache (MiB)')
    ax3.set_ylabel('Flush Time (ms)')
    ax3.legend(title='Version')
    ax3.tick_params(axis='x', rotation=45)
    
    # Plot 4: Max flush time (Bar plot)
    ax4 = axes[1, 1]
    max_flush_pivot = flush_df.pivot(index='data_size_mib', columns='version', values='max_flush_time')
    max_flush_pivot.plot(kind='bar', ax=ax4, color=['#2E86AB', '#A23B72'])
    ax4.set_title('Max FlushSnapshotToDisk Time', fontweight='bold')
    ax4.set_xlabel('dbcache (MiB)')
    ax4.set_ylabel('Flush Time (ms)')
    ax4.legend(title='Version')
    ax4.grid(True, alpha=0.3)
    
    plt.tight_layout()
    plt.savefig('benchmark_comparison.png', dpi=300, bbox_inches='tight')
    plt.close()
    
    # Create detailed comparison table
    comparison_df = hyperfine_df.merge(flush_df, on=['version', 'data_size_mib'], how='outer')
    
    print("\nDetailed Performance Comparison:")
    print("=" * 80)
    for size in sorted(comparison_df['data_size_mib'].unique()):
        print(f"\ndbcache: {size}MiB")
        print("-" * 40)
        size_data = comparison_df[comparison_df['data_size_mib'] == size]
        for _, row in size_data.iterrows():
            print(f"{row['version']:>10}: Mean Time: {row['mean_time']:.2f}s, "
                  f"Avg Flush: {row['avg_flush_time']:.2f}ms, "
                  f"CPU: {row['user_cpu'] + row['system_cpu']:.4f}s")
    
    # Performance improvement calculation
    print("\nPerformance Improvement (956a6b4 vs master):")
    print("=" * 50)
    for size in sorted(hyperfine_df['data_size_mib'].unique()):
        master_time = hyperfine_df[(hyperfine_df['version'] == 'master') & 
                                  (hyperfine_df['data_size_mib'] == size)]['mean_time'].iloc[0]
        commit_time = hyperfine_df[(hyperfine_df['version'] == '956a6b4') & 
                                  (hyperfine_df['data_size_mib'] == size)]['mean_time'].iloc[0]
        improvement = ((master_time - commit_time) / master_time) * 100
        print(f"{size:>6}MiB: {improvement:+6.2f}% ({'faster' if improvement > 0 else 'slower'})")

if __name__ == "__main__":
    create_plots()
    print("\nPlots saved as 'benchmark_comparison.png'")