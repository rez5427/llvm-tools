import json
import re
import subprocess
import shutil
from pathlib import Path


def load_config():
    """从JSON文件加载配置"""
    config_file = Path(__file__).parent / "config.json"
    try:
        with open(config_file, 'r') as f:
            config = json.load(f)
        print(f"成功加载配置文件: {config_file}")
    except FileNotFoundError:
        print(f"错误: 配置文件 {config_file} 不存在")
        raise
    except json.JSONDecodeError as e:
        print(f"错误: 配置文件格式无效: {e}")
        raise
    
    # 设置路径
    LLVM_BIN = Path(config["paths"]["llvm_bin"])
    GCC_BIN = Path(config["paths"]["gcc_bin"])
    CLANG_BIN = LLVM_BIN / "clang"
    EXTRACT = LLVM_BIN / "llvm-extract"
    CBE = LLVM_BIN / "llvm-cbe"
    OPT = LLVM_BIN / "opt"
    
    return {
        "LLVM_BIN": LLVM_BIN,
        "GCC_BIN": GCC_BIN,
        "CLANG_BIN": CLANG_BIN,
        "EXTRACT": EXTRACT,
        "CBE": CBE,
        "OPT": OPT,
        "compile_flags": config["compile_flags"],
        "opt_flags": config.get("opt_flags", []),
        "timeout": config["timeout"],
        "input_paths": config.get("input_paths", []),
        "output_dir": config.get("output_dir", "comparison_results")
    }


def strip_asm(asm_path):
    """统计汇编指令行数（过滤无关内容）"""
    try:
        count = 0
        with open(asm_path, 'r') as f:
            for line in f:
                # 先删除注释
                if '//' in line:
                    line = line[:line.index('//')]
                stripped = line.strip()
                if not stripped: continue  # 跳过空行
                if stripped.startswith('.'): continue  # 跳过伪指令
                if stripped.startswith('#'): continue  # 跳过注释
                if stripped.endswith(':'): continue  # 跳过标签
                count += 1
        return count
    except:
        return 0


def collect_ll_files(input_path):
    """收集要处理的.ll文件"""
    ll_files = []
    
    if input_path.is_file() and input_path.suffix == ".ll":
        ll_files.append(input_path)
    elif input_path.is_dir():
        ll_files = list(input_path.rglob("*.ll"))
    else:
        print(f"警告: 跳过无效路径 {input_path}")
        return []
    
    if not ll_files:
        print(f"在 {input_path} 中没有找到.ll文件")
        return []
    
    return ll_files


def extract_function_names(ll_path):
    """从.ll文件中提取函数名"""
    try:
        with open(ll_path, 'r') as f:
            ll_content = f.read()
        
        # 使用正则表达式提取函数名
        func_names = re.findall(r'define\s+(?:internal\s+)?[^@]*@([a-zA-Z_$][\w$.]*)\(', ll_content)
        
        if not func_names:
            print(f"在 {ll_path} 中没有找到函数定义")
            return []
        
        return func_names
    except Exception as e:
        print(f"读取文件 {ll_path} 失败: {e}")
        return []


def run_optimization_pipeline(bc_file, output_dir, func_name, config):
    """运行优化管道并记录每一步的优化结果"""
    opt_log_file = output_dir / f"{func_name}_opt_steps.log"
    
    try:
        opt_cmd = [
            str(config["OPT"]),
            str(bc_file),
            *config["opt_flags"]
        ]
        
        with open(opt_log_file, 'w') as log_file:
            subprocess.run(opt_cmd, stdout=log_file, stderr=subprocess.STDOUT, check=True)
        
        return opt_log_file
    except subprocess.CalledProcessError as e:
        print(f"优化步骤记录失败: {e}")
        if opt_log_file.exists():
            opt_log_file.unlink()
        return None
    except Exception as e:
        print(f"优化步骤记录发生意外错误: {e}")
        if opt_log_file.exists():
            opt_log_file.unlink()
        return None


def process_function(ll_path, func, output_dir, config, 
                    keep_files=False, enable_timeout=False, 
                    enable_opt_logging=False, copy_ll=False):
    """
    通用的函数处理函数
    
    Args:
        ll_path: LLVM IR文件路径
        func: 函数名
        output_dir: 输出目录
        config: 配置字典
        keep_files: 是否保留中间文件（默认False，用于compare模式）
        enable_timeout: 是否启用超时机制（默认False）
        enable_opt_logging: 是否启用优化步骤记录（默认False）
        copy_ll: 是否复制原始LL文件（默认False）
    
    Returns:
        处理结果字典或None（失败时）
    """
    # 清理函数名中的特殊字符
    clean_func = re.sub(r'[^\w]', '_', func)
    
    # 定义文件路径
    bc_file = output_dir / f"{clean_func}.bc"
    c_file = output_dir / f"{clean_func}.c"
    s_gcc = output_dir / f"{clean_func}_gcc.s"
    s_clang = output_dir / f"{clean_func}_clang.s"
    ll_copy = output_dir / f"{clean_func}.ll" if copy_ll else None
    
    timeout = config.get("timeout") if enable_timeout else None
    
    try:
        # 1. 提取函数到bc文件
        extract_cmd = [str(config["EXTRACT"]), "-func="+func, str(ll_path), "-o", str(bc_file)]
        subprocess.run(extract_cmd, check=True, stdout=subprocess.DEVNULL, 
                      stderr=subprocess.DEVNULL, timeout=timeout)
        
        # 2. 如果需要，从bc文件生成单个函数的LL文件
        if copy_ll and ll_copy:
            # 使用llvm-dis将bc文件转换为ll文件（只包含提取的函数）
            dis_cmd = [str(config["LLVM_BIN"] / "llvm-dis"), str(bc_file), "-o", str(ll_copy)]
            subprocess.run(dis_cmd, check=True, stdout=subprocess.DEVNULL, 
                          stderr=subprocess.DEVNULL, timeout=timeout)
        
        # 3. 运行优化管道并记录（如果需要）
        opt_log_file = None
        if enable_opt_logging:
            opt_log_file = run_optimization_pipeline(bc_file, output_dir, clean_func, config)
        
        # 4. 生成C代码
        cbe_cmd = [str(config["CBE"]), str(bc_file), "-o", str(c_file)]
        subprocess.run(cbe_cmd, check=True, stdout=subprocess.DEVNULL, 
                      stderr=subprocess.DEVNULL, timeout=timeout)
        
        # 5. GCC编译
        gcc_cmd = [str(config["GCC_BIN"]), *config["compile_flags"]["gcc"], str(c_file), "-o", str(s_gcc)]
        subprocess.run(gcc_cmd, check=True, stdout=subprocess.DEVNULL, 
                      stderr=subprocess.DEVNULL, timeout=timeout)
        
        # 6. Clang编译
        clang_cmd = [str(config["CLANG_BIN"]), *config["compile_flags"]["clang"], str(c_file), "-o", str(s_clang)]
        subprocess.run(clang_cmd, check=True, stdout=subprocess.DEVNULL, 
                      stderr=subprocess.DEVNULL, timeout=timeout)
        
        # 7. 统计指令行数
        gcc_count = strip_asm(s_gcc)
        clang_count = strip_asm(s_clang)
        
        # 8. 计算差异百分比
        if gcc_count > 0:
            diff_percent = ((clang_count - gcc_count) / gcc_count) * 100
        else:
            diff_percent = 0 if clang_count == 0 else float('inf')
        
        # 9. 文件清理策略
        if not keep_files:
            # compare模式：只保留汇编文件，删除中间文件
            for f in [bc_file, c_file]:
                if f.exists():
                    f.unlink()
            if ll_copy and ll_copy.exists():
                ll_copy.unlink()
        else:
            # extract模式：删除bc文件但保留其他
            if bc_file.exists():
                bc_file.unlink()
        
        return {
            "func": func,
            "gcc_lines": gcc_count,
            "clang_lines": clang_count,
            "diff_percent": diff_percent,
            "opt_log_created": opt_log_file is not None if enable_opt_logging else False
        }
    
    except subprocess.TimeoutExpired:
        # 清理可能残留的临时文件
        cleanup_files = [bc_file, c_file, s_gcc, s_clang]
        if ll_copy:
            cleanup_files.append(ll_copy)
        for f in cleanup_files:
            if f.exists():
                f.unlink()
        if enable_opt_logging:
            opt_log = output_dir / f"{clean_func}_opt_steps.log"
            if opt_log.exists():
                opt_log.unlink()
        return None
        
    except (subprocess.CalledProcessError, Exception) as e:
        if enable_timeout:
            # compare模式：静默处理错误
            pass
        else:
            # extract模式：打印错误信息
            error_type = "处理函数" if isinstance(e, subprocess.CalledProcessError) else "处理函数时发生意外错误"
            print(f"{error_type} {func} 时出错: {e}")
        
        # 清理文件
        cleanup_files = [bc_file, c_file, s_gcc, s_clang]
        if ll_copy:
            cleanup_files.append(ll_copy)
        for f in cleanup_files:
            if f.exists():
                f.unlink()
        if enable_opt_logging:
            opt_log = output_dir / f"{clean_func}_opt_steps.log"
            if opt_log.exists():
                opt_log.unlink()
        return None