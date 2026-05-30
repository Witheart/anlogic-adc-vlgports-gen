import sqlite3
import re

# 1. 连接数据库
db_path = r'F:\0020_Spacemit\BS01MBK3\Pinmap\pin.db'
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# 2. 执行查询（不再排除 K3，只过滤固定的非信号行）
query = """
SELECT "所属模块", "方向", "名称", "处理方向后名称", "位号"
FROM "BS01MBK3-CPLD-Pin"
WHERE "所属CPLD" = '1'
  AND "方向" != '-';
"""

cursor.execute(query)
rows = cursor.fetchall()

# 3. 数据清洗与统一解析
processed_signals = []
dir_order_map = {'I': 1, 'O': 2, 'B': 3}

for row in rows:
    module_name, direction, original_name, processed_name, pin_number = row

    direction = direction.strip()
    pin_str = pin_number.strip() if pin_number else "UNASSIGNED"

    # 初始化最终生成的信号名、用于排序的基准名和索引
    adc_signal_name = ""
    sort_base_name = ""
    sort_index = 0

    # 针对 K3 模块的总线信号进行特殊方括号 [idx] 解析
    if module_name == 'K3':
        # 正则提取末尾数字作为总线索引
        match = re.search(r'(\d+)$', original_name.strip())
        if match:
            index_str = match.group(1)
            sort_index = int(index_str)  # 转为整型用于精确数字排序

            # 截取去掉数字后的主体
            name_body = original_name[:-len(index_str)]

            # 处理 # 号
            has_hash = False
            if '#' in name_body:
                has_hash = True
                name_body = name_body.replace('#', '_')

            # 拼接方向前缀
            prefix = {'I': 'i_', 'O': 'o_', 'B': 'io_'}.get(direction, 'i_')
            verilog_base = prefix + name_body
            if has_hash:
                verilog_base += '_n'

            # 消除可能产生的双下划线
            verilog_base = verilog_base.replace('__', '_')

            # 组合成要求的标准方括号格式：base_name[index]
            adc_signal_name = f"{verilog_base}[{index_str}]"
            sort_base_name = verilog_base
        else:
            # 容错：如果 K3 模块有信号末尾不带数字，降级使用标准命名
            adc_signal_name = processed_name
            sort_base_name = processed_name
    else:
        # 非 K3 模块，直接使用之前已经在数据库中处理好的标准名称
        adc_signal_name = processed_name
        sort_base_name = processed_name

    # 将清洗后的完整数据放入列表
    processed_signals.append({
        'module': module_name,
        'direction': direction,
        'adc_name': adc_signal_name,
        'pin': pin_str,
        'sort_base': sort_base_name,
        'sort_idx': sort_index
    })

# 4. 核心四级精准排序：
# 1) 所属模块字母序 -> 2) 方向(I->O->B) -> 3) 信号基准名字母序 -> 4) 数组索引数字大小
processed_signals.sort(key=lambda x: (
    x['module'],
    dir_order_map.get(x['direction'], 4),
    x['sort_base'],
    x['sort_idx']
))

# 5. 打印输出统一的 ADC 约束文件
print("# =================================================")
print("# Anlogic CPLD Full Constraint File (.adc)")
print("# Auto-Generated")
print("# 注意：时钟信号没有显示在输出内容中")
print("# =================================================\n")

current_module = None

for sig in processed_signals:
    # 当“所属模块”变化时，输出模块大标题
    if sig['module'] != current_module:
        if current_module is not None:
            print()
        print(f"# {sig['module']} 信号")
        current_module = sig['module']

    # 格式化对齐大括号内的信号名和 LOCATION
    signal_part = f"{{ {sig['adc_name'].ljust(35)} }}"
    pin_part = f"LOCATION = {sig['pin'].ljust(4)};"

    # 根据输入/输出来决定是否配置驱动强度（上下拉按要求统一为 NONE）
    if sig['direction'] == 'I':
        constraint = f"set_pin_assignment\t{signal_part}\t{{ {pin_part} IOSTANDARD = LVCMOS33; PULLTYPE = NONE; }}"
    else:
        constraint = f"set_pin_assignment\t{signal_part}\t{{ {pin_part} IOSTANDARD = LVCMOS33; DRIVESTRENGTH = 8; PULLTYPE = NONE; }}"

    print(constraint)

# 6. 关闭连接
conn.close()