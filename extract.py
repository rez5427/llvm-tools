import os
import re
import subprocess
import argparse
import shutil
from pathlib import Path
from utils import load_config, extract_function_names, process_function_with_detailed_logging

config = load_config()




def main():
    # Parse command line arguments
    parser = argparse.ArgumentParser(description="Generate function assembly based on input LL file")
    parser.add_argument("ll_file", help="Input .ll file path")
    parser.add_argument("-o", "--output", default="out", help="Output directory path")
    parser.add_argument("-f", "--function", help="Specify function name to process (optional, processes all functions if not specified)")
    parser.add_argument("--keep-bc", action="store_true", help="Keep intermediate .bc files")
    
    args = parser.parse_args()
    
    ll_path = Path(args.ll_file)
    if not ll_path.exists() or not ll_path.is_file():
        print(f"Error: File {ll_path} does not exist or is not a file")
        return
    
    # Prepare output directory
    output_root = Path(args.output)
    output_root.mkdir(parents=True, exist_ok=True)
    
    # Extract function names
    all_func_names = extract_function_names(ll_path, config)
    if not all_func_names:
        return
    
    # Decide which functions to process based on parameters
    if args.function:
        if args.function in all_func_names:
            func_names = [args.function]
            print(f"Processing specified function in {ll_path.name}: {args.function}")
        else:
            print(f"Error: Function '{args.function}' not found in {ll_path.name}")
            print(f"Available functions: {', '.join(all_func_names)}")
            return
    else:
        func_names = all_func_names
        print(f"Processing {ll_path.name} ({len(func_names)} functions)")
        
        # Clean up entire output directory for this ll file if processing all functions
        ll_filename = ll_path.stem
        ll_output_dir = output_root / ll_filename
        if ll_output_dir.exists():
            shutil.rmtree(ll_output_dir)
            print(f"Cleaned up existing output directory: {ll_output_dir}")
        ll_output_dir.mkdir(parents=True, exist_ok=True)
    
    # Create output directory based on LL filename (if not already created)
    if not 'll_output_dir' in locals():
        ll_filename = ll_path.stem
        ll_output_dir = output_root / ll_filename
        ll_output_dir.mkdir(parents=True, exist_ok=True)
    
    # Copy complete LL file to parent directory
    full_ll_copy = ll_output_dir / f"{ll_filename}.ll"
    shutil.copy(ll_path, full_ll_copy)
    print(f"Copied complete LL file to: {full_ll_copy}")
    
    # Process all functions
    total_count = 0
    success_count = 0
    opt_success_count = 0
    
    for func in func_names:
        # Create subdirectory for each function
        clean_func_name = re.sub(r'[^\w]', '_', func)
        func_output_dir = ll_output_dir / clean_func_name
        func_output_dir.mkdir(parents=True, exist_ok=True)
        
        total_count += 1
        print(f"Processing function: {func}")
        
        # Process function - using detailed logging version
        result = process_function_with_detailed_logging(ll_path, func, func_output_dir, config)
        # Check if processing was successful (empty status string indicates success)
        is_success = result.get('status') == ''
        
        if is_success:
            success_count += 1
            if result.get("opt_log_created"):
                opt_success_count += 1

            # Display instruction counts
            clang_ll_info = ""
            if result.get("clang_ll_success"):
                clang_ll_info = f", clang (from LL) instructions: {result.get('clang_ll_lines', 0)}"
            print(f"  Successfully generated files! gcc instructions: {result['gcc_lines']}, clang (from C) instructions: {result['clang_lines']}{clang_ll_info}, difference: {result['diff_percent']:.1f}%")

            # List generated files
            print(f"  Generated files:")
            print(f"    - {clean_func_name}.ll (LLVM IR copy)")
            print(f"    - {clean_func_name}.c (Generated C program)")
            print(f"    - {clean_func_name}_gcc.s (GCC assembly)")
            print(f"    - {clean_func_name}_clang.s (Clang assembly from C)")
            if result.get("clang_ll_success"):
                print(f"    - {clean_func_name}_clang_from_ll.s (Clang assembly from LL)")
            if result.get("opt_log_created"):
                print(f"    - logs/{clean_func_name}_clang_opt_steps.log (Clang IR optimization log)")
            if result.get("gcc_opt_log_created"):
                print(f"    - logs/{clean_func_name}_gcc_opt_steps.log (GCC optimization log)")
            if result.get("llc_log_created"):
                print(f"    - logs/{clean_func_name}_llc_backend.log (LLC backend log)")
            print(f"  Files saved in: {func_output_dir}")
        else:
            print(f"  Processing failed: {result['status']}")
            # If processing failed, delete empty directory
            if func_output_dir.exists() and not any(func_output_dir.iterdir()):
                func_output_dir.rmdir()
    
    print(f"\nProcessing completed!")
    print(f"  LL file: {ll_path}")
    print(f"  Total attempted to process {total_count} functions")
    print(f"  Successfully processed {success_count} functions")
    print(f"  Successfully recorded optimization steps for {opt_success_count} functions")
    print(f"  Output directory: {ll_output_dir.absolute()}")

if __name__ == "__main__":
    main()
