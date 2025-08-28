import os
import re
import subprocess
import argparse
import csv
from pathlib import Path
from utils import load_config, strip_asm, process_function, collect_ll_files, extract_function_names

config = load_config()

def generate_filename_from_path(path):
    """从路径生成简短的文件名"""
    import hashlib
    path_str = str(path)
    # 取路径最后两级目录 + hash前8位
    parts = Path(path_str).parts
    if len(parts) >= 2:
        short_name = f"{parts[-2]}_{parts[-1]}"
    else:
        short_name = parts[-1] if parts else "unknown"
    
    # 添加hash避免冲突
    hash_short = hashlib.md5(path_str.encode()).hexdigest()[:8]
    return f"{short_name}_{hash_short}.csv"

def main():
    # 解析命令行参数
    parser = argparse.ArgumentParser(description="比较GCC和Clang生成的汇编指令数量")
    parser.add_argument("-c", "--use-config", action="store_true", help="使用配置文件中的路径")
    parser.add_argument("input", nargs="?", help="输入.ll文件或包含.ll文件的目录（可选，如果使用-c参数）")
    parser.add_argument("-o", "--output", help="输出目录或CSV文件路径")
    
    args = parser.parse_args()
    
    # 确定输入路径和输出目录
    if args.use_config:
        if "input_paths" not in config:
            print("错误: 配置文件中缺少 'input_paths' 字段")
            print(f"配置文件包含的字段: {list(config.keys())}")
            return
        input_paths = [Path(p) for p in config["input_paths"]]
        output_dir = Path(config.get("output_dir", "comparison_results"))
    else:
        if not args.input:
            parser.error("必须提供输入路径或使用 -c 参数")
        input_paths = [Path(args.input)]
        if args.output:
            output_dir = Path(args.output)
        else:
            output_dir = Path("comparison_results")
    
    # 创建输出目录
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # 临时工作目录
    work_dir = Path("temp_workdir")
    work_dir.mkdir(exist_ok=True)
    
    try:
        # 处理每个输入路径
        for input_path in input_paths:
            # 收集要处理的.ll文件
            ll_files = collect_ll_files(input_path)
            if not ll_files:
                continue
            
            # 生成输出文件名
            output_filename = generate_filename_from_path(input_path)
            output_file = output_dir / output_filename
            
            print(f"\n处理输入路径: {input_path}")
            print(f"输出文件: {output_file}")
            
            # 准备CSV输出
            with open(output_file, 'w', newline='') as csvfile:
                csv_writer = csv.writer(csvfile)
                csv_writer.writerow(["Function", "GCC Instructions", "Clang Instructions", "Diff %", "LL File"])
                
                total_functions = 0
                processed_functions = 0
                
                print(f"找到 {len(ll_files)} 个.ll文件")
                
                for ll_path in ll_files:
                    # 提取函数名
                    func_names = extract_function_names(ll_path)
                    if not func_names:
                        continue
                        
                    total_functions += len(func_names)
                    print(f"处理 {ll_path.name} ({len(func_names)} 个函数)")
                    
                    for func in func_names:
                        # 清理函数名中的特殊字符
                        clean_func = re.sub(r'[^\w]', '_', func)
                        
                        result = process_function(ll_path, func, work_dir, config, 
                                                 keep_files=False, enable_timeout=True)
                        if result is None:
                            continue
                        
                        processed_functions += 1

                        print(f"  处理函数: {func} gcc: {result['gcc_lines']}, clang: {result['clang_lines']}, diff: {result['diff_percent']:.1f}%")
                        
                        if result['gcc_lines'] < result['clang_lines']:
                          # 写入CSV
                          csv_writer.writerow([
                              result["func"],
                              result["gcc_lines"],
                              result["clang_lines"],
                              f"{result['diff_percent']:.1f}%",
                              str(ll_path)
                          ])
                        
                        # 实时显示进度
                        if processed_functions % 10 == 0:
                            print(f"已处理 {processed_functions}/{total_functions} 个函数...")
                
                print(f"完成处理 {input_path}: {processed_functions}/{total_functions} 个函数")
    
    finally:
        # 清理临时目录
        for file in work_dir.glob("*"):
            file.unlink()
        work_dir.rmdir()
        
        print(f"\n所有路径处理完成!")
        print(f"  结果已保存到目录: {output_dir}")

if __name__ == "__main__":
    main()
