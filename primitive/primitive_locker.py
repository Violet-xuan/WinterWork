import random
from pyverilog.vparser.parser import parse
import pyverilog.vparser.ast as vast
import pyverilog.ast_code_generator.codegen as codegen

class PrimitiveLocker:
    def __init__(self, input_file):
        self.input_file = input_file
        # 范式 1：解析 AST。注意处理新版 API 可能不带 preprocess 参数的情况
        self.ast, _ = parse([input_file])
        self.definition = self.ast.description.definitions[0]
        # 提取所有的 wire 和 instance 输出，作为备选“手术位置”
        self.candidate_wires = self._get_all_wires()

    def _get_all_wires(self):
        """扫描 AST，找到所有可以被切断的信号线名"""
        wires = []
        for item in self.definition.items:
            if isinstance(item, vast.InstanceList):
                # 门级电路中，每个实例的第一个端口通常是输出
                inst = item.instances[0]
                wires.append(inst.portlist[0].argname.name)
        return list(set(wires))

    def select_wires(self, mode='RLL', num=1):
        """
        核心算法范式：决定在哪加锁
        """
        if mode == 'RLL':
            # RLL 范式：纯随机选择
            return random.sample(self.candidate_wires, num)
        
        elif mode == 'SLL':
            # SLL 范式：模拟干扰。实际需要复杂的灵敏度计算
            # 这里简化演示：优先选择连接到最多门的信号线
            print("[Info] Analyzing interference for SLL...")
            return self.candidate_wires[:num] 
            
        elif mode == 'FLL':
            # FLL 范式：故障影响。选择扇出（Fan-out）最大的线
            # 这里简化演示：逻辑上这些线报错会扩散到更多输出端
            return sorted(self.candidate_wires, key=lambda x: len(x), reverse=True)[:num]

    def apply_locking(self, target_wires):
        """
        逻辑实现范式：执行“剪开-插入-重连”手术
        """
        new_items = []
        # 1. 动态增加全局密钥输入端口：input [n:0] key_input;
        key_len = len(target_wires)
        key_port = vast.Input('key_input', width=vast.Width(vast.IntConstant(key_len-1), vast.IntConstant(0)))
        new_items.append(key_port)

        # 记录已处理的锁索引
        lock_idx = 0
        
        for item in self.definition.items:
            # 识别是否为目标实例
            if isinstance(item, vast.InstanceList):
                inst = item.instances[0]
                out_name = inst.portlist[0].argname.name
                
                if out_name in target_wires:
                    # --- 核心上锁逻辑：隔离与劫持 ---
                    raw_name = f"{out_name}_raw"
                    # A. 修改原门输出为 raw 信号
                    inst.portlist[0].argname = vast.Identifier(raw_name)
                    
                    # B. 声明内部临时线：wire N22_raw;
                    new_items.append(vast.Wire(raw_name))
                    new_items.append(item)
                    
                    # C. 注入 XOR 锁：xor LOCK_x (N22, N22_raw, key_input[x]);
                    # 构建 key_input[idx] 的访问节点
                    key_bit_access = vast.Pointer(vast.Identifier('key_input'), vast.IntConstant(lock_idx))
                    
                    xor_ports = [
                        vast.PortArg(None, vast.Identifier(out_name)),    # 最终输出名不变
                        vast.PortArg(None, vast.Identifier(raw_name)),    # 接原始逻辑
                        vast.PortArg(None, key_bit_access)                # 接密钥位
                    ]
                    xor_inst = vast.Instance('xor', f'LOCK_INST_{lock_idx}', xor_ports, ())
                    new_items.append(vast.InstanceList('xor', (), (xor_inst,)))
                    
                    lock_idx += 1
                    continue
            
            new_items.append(item)
        
        self.definition.items = tuple(new_items)

    def save(self, output_file):
        gen = codegen.ASTCodeGenerator()
        with open(output_file, 'w') as f:
            f.write(gen.visit(self.ast))

# --- 使用示例 ---
if __name__ == "__main__":
    locker = PrimitiveLocker('c17.v')
    targets = locker.select_wires(mode='RLL', num=2) # 切换为 SLL 或 FLL
    locker.apply_locking(targets)
    locker.save('c17_locked_final.v')