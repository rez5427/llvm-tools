import os
import re
import subprocess
import argparse
import shutil
from pathlib import Path
from utils import load_config, process_function, extract_function_names

config = load_config()




def main():
    # 解析命令行参数
    parser = argparse.ArgumentParser(description="根据输入的LL文件生成函数汇编")
    parser.add_argument("ll_file", help="输入的.ll文件路径")
    parser.add_argument("-o", "--output", default="out", help="输出目录路径")
    parser.add_argument("-f", "--function", help="指定要处理的函数名（可选，不指定则处理所有函数）")
    parser.add_argument("--keep-bc", action="store_true", help="保留中间.bc文件")
    
    args = parser.parse_args()
    
    ll_path = Path(args.ll_file)
    if not ll_path.exists() or not ll_path.is_file():
        print(f"错误: 文件 {ll_path} 不存在或不是文件")
        return
    
    # 准备输出目录
    output_root = Path(args.output)
    output_root.mkdir(parents=True, exist_ok=True)
    
    # 提取函数名
    all_func_names = extract_function_names(ll_path)
    if not all_func_names:
        return
    
    # 根据参数决定处理哪些函数
    if args.function:
        if args.function in all_func_names:
            func_names = [args.function]
            print(f"处理 {ll_path.name} 中的指定函数: {args.function}")
        else:
            print(f"错误: 在 {ll_path.name} 中没有找到函数 '{args.function}'")
            print(f"可用的函数: {', '.join(all_func_names)}")
            return
    else:
        func_names = all_func_names
        print(f"处理 {ll_path.name} ({len(func_names)} 个函数)")
    
    # 创建基于LL文件名的输出目录
    ll_filename = ll_path.stem
    ll_output_dir = output_root / ll_filename
    ll_output_dir.mkdir(parents=True, exist_ok=True)
    
    # 复制完整的LL文件到上级目录
    full_ll_copy = ll_output_dir / f"{ll_filename}.ll"
    shutil.copy(ll_path, full_ll_copy)
    print(f"复制完整LL文件到: {full_ll_copy}")
    
    # 处理所有函数
    total_count = 0
    success_count = 0
    opt_success_count = 0
    
    for func in func_names:
        # 为每个函数创建子目录
        clean_func_name = re.sub(r'[^\w]', '_', func)
        func_output_dir = ll_output_dir / clean_func_name
        func_output_dir.mkdir(parents=True, exist_ok=True)
        
        total_count += 1
        print(f"处理函数: {func}")
        
        # 处理函数
        result = process_function(ll_path, func, func_output_dir, config, 
                                 keep_files=True, enable_opt_logging=True, copy_ll=True)
        if result is not None:
            success_count += 1
            if result["opt_log_created"]:
                opt_success_count += 1
            print(f"  成功生成文件! gcc指令数: {result['gcc_lines']}, clang指令数: {result['clang_lines']}, 差异: {result['diff_percent']:.1f}%")
            # 列出生成的文件
            print(f"  生成的文件:")
            print(f"    - {clean_func_name}.ll (LLVM IR副本)")
            print(f"    - {clean_func_name}.c (生成的C语言程序)")
            print(f"    - {clean_func_name}_gcc.s (GCC汇编)")
            print(f"    - {clean_func_name}_clang.s (Clang汇编)")
            if result["opt_log_created"]:
                print(f"    - {clean_func_name}_opt_steps.log (优化步骤记录)")
            print(f"  文件保存在: {func_output_dir}")
        else:
            # 如果处理失败，删除空目录
            if func_output_dir.exists() and not any(func_output_dir.iterdir()):
                func_output_dir.rmdir()
    
    print(f"\n处理完成!")
    print(f"  LL文件: {ll_path}")
    print(f"  总共尝试处理 {total_count} 个函数")
    print(f"  成功处理 {success_count} 个函数")
    print(f"  成功记录优化步骤 {opt_success_count} 个函数")
    print(f"  输出目录: {ll_output_dir.absolute()}")

if __name__ == "__main__":
    main()
