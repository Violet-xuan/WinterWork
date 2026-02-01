import sys
from pyverilog.vparser.parser import parse
import pyverilog.ast_code_generator.codegen as codegen
import pyverilog.vparser.ast as vast

def run_logic_locking(input_file, output_file):
    print(f"[*] 正在读取 Benchmark: {input_file}")
    
    # 修正点：新版 PyVerilog 建议直接传递文件名
    # 如果环境有问题，确保 iverilog 在 PATH 中
    try:
        ast, _ = parse([input_file]) 
    except Exception as e:
        print(f"[!] 解析失败: {e}")
        return

    definition = ast.description.definitions[0]
    
    # --- 范式总结 1: 动态增加端口 ---
    # 在端口列表增加 key_bit
    new_key = vast.Input('key_bit')
    definition.items = (new_key,) + definition.items

    print("[*] 正在执行 Primitive Locking (操作 NAND2_6)...")
    
    new_items = []
    found = False
    
    for item in definition.items:
        # --- 范式总结 2: 实例识别与信号劫持 ---
        if isinstance(item, vast.InstanceList) and item.instances[0].name == 'NAND2_6':
            found = True
            inst = item.instances[0]
            
            # 劫持输出：N23 -> N23_raw
            original_out = inst.portlist[0].argname
            inst.portlist[0].argname = vast.Identifier('N23_raw')
            
            # 插入 wire N23_raw;
            new_items.append(vast.Wire('N23_raw'))
            new_items.append(item)
            
            # --- 范式总结 3: 逻辑注入 (XOR Lock) ---
            # 创建 xor (N23, N23_raw, key_bit);
            xor_ports = [
                vast.PortArg(None, vast.Identifier('N23')),
                vast.PortArg(None, vast.Identifier('N23_raw')),
                vast.PortArg(None, vast.Identifier('key_bit'))
            ]
            xor_inst = vast.Instance('xor', 'XOR_LOCK', xor_ports, None)
            new_items.append(vast.InstanceList('xor', (), (xor_inst,)))
            continue
            
        new_items.append(item)

    if found:
        definition.items = tuple(new_items)
        gen = codegen.ASTCodeGenerator()
        with open(output_file, 'w') as f:
            f.write(gen.visit(ast))
        print(f"[OK] 上锁成功！请查看 {output_file}")

if __name__ == '__main__':
    run_logic_locking('c17.v', 'c17_locked.v')