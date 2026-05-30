import sqlite3
import re

# 1. 连接数据库
db_path = r'F:\0020_Spacemit\BS01MBK3\Pinmap\pin.db'
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# 2. 执行查询（过滤固定的非信号行）
query = """
SELECT "所属模块", "方向", "名称", "处理方向后名称", "位号"
FROM "BS01MBK3-CPLD-Pin"
WHERE "所属CPLD" = '1'
  AND "方向" != '-';
"""

cursor.execute(query)
rows = cursor.fetchall()

# 3. 数据清洗与严格正则解析
raw_signals = []
dir_order_map = {'I': 1, 'O': 2, 'B': 3}

# 用于记录和识别差分对的集合
p_keys = set()
n_keys = set()

for row in rows:
    module_name, direction, original_name, processed_name, pin_number = row

    direction = direction.strip()
    pin_str = pin_number.strip() if pin_number else "UNASSIGNED"
    ori_name_strip = original_name.strip()

    # 初始化最终生成的信号名、用于排序的基准名和索引
    adc_signal_name = ""
    sort_base_name = ""
    sort_index = 0
    diff_type = None
    diff_base = ""

    # 核心修改点：严格正则匹配差分对特征 (匹配 _P 或 _N 结尾，且后面可能跟数字)
    # 例如: EDP_AUX_KM_A_P13 -> diff_base: EDP_AUX_KM_A, diff_type: P, index_str: 13
    diff_match = re.search(r'^(.*)_(P|N)(\d*)$', ori_name_strip)

    if diff_match:
        diff_base = diff_match.group(1)
        diff_type = diff_match.group(2)
        index_str = diff_match.group(3)
        if index_str:
            sort_index = int(index_str)
    else:
        index_str = ""

    # 处理名称格式化 (包含 K3 模块的方括号转换)
    if module_name == 'K3':
        prefix = {'I': 'i_', 'O': 'o_', 'B': 'io_'}.get(direction, 'i_')

        if diff_match:
            # 它是严格匹配的差分对信号
            name_body = diff_base + '_' + diff_type
            if '#' in name_body:
                name_body = name_body.replace('#', '_') + '_n'
            
            verilog_base = prefix + name_body
            verilog_base = verilog_base.replace('__', '_')

            # 组合成标准的方括号格式（如果有数字）
            if index_str:
                adc_signal_name = f"{verilog_base}[{index_str}]"
            else:
                adc_signal_name = verilog_base
            sort_base_name = verilog_base
        else:
            # 非差分对的 K3 普通信号，尝试提取末尾数字转换为方括号
            norm_match = re.search(r'^(.*?)(\d+)$', ori_name_strip)
            if norm_match:
                name_body = norm_match.group(1)
                idx_str = norm_match.group(2)
                sort_index = int(idx_str)

                if '#' in name_body:
                    name_body = name_body.replace('#', '_') + '_n'
                
                verilog_base = prefix + name_body
                verilog_base = verilog_base.replace('__', '_')

                adc_signal_name = f"{verilog_base}[{idx_str}]"
                sort_base_name = verilog_base
            else:
                # 完全没有数字的普通信号
                name_body = ori_name_strip
                if '#' in name_body:
                    name_body = name_body.replace('#', '_') + '_n'
                verilog_base = prefix + name_body
                verilog_base = verilog_base.replace('__', '_')
                
                adc_signal_name = verilog_base
                sort_base_name = verilog_base
    else:
        # 非 K3 模块，直接使用已在数据库中处理好的名称
        adc_signal_name = processed_name
        sort_base_name = processed_name
        
        # 仅用于完善四级排序的数字提取
        if not diff_match:
            norm_match = re.search(r'(\d+)$', processed_name.strip())
            if norm_match:
                sort_index = int(norm_match.group(1))

    # 构建单条信号的完整解析字典
    # 差分键 (diff_key) 用于后续精准寻找另一半
    sig_data = {
        'module': module_name,
        'direction': direction,
        'adc_name': adc_signal_name,
        'pin': pin_str,
        'sort_base': sort_base_name,
        'sort_idx': sort_index,
        'diff_type': diff_type,
        'diff_key': (module_name, direction, diff_base, sort_index) if diff_type else None
    }

    # 分别归类 P 端与 N 端
    if diff_type == 'P':
        p_keys.add(sig_data['diff_key'])
    elif diff_type == 'N':
        n_keys.add(sig_data['diff_key'])

    raw_signals.append(sig_data)

# 取交集，找出在同一模块、同方向、同基准名、同索引下成对出现的差分对组合
valid_diff_keys = p_keys.intersection(n_keys)

# 第二阶段：过滤与标记
processed_signals = []
for sig in raw_signals:
    if sig['diff_key'] in valid_diff_keys:
        if sig['diff_type'] == 'N':
            # 命中：成对差分信号的 N 端 -> 直接丢弃，不输出约束
            continue
        elif sig['diff_type'] == 'P':
            # 命中：成对差分信号的 P 端 -> 保留，并标记为 LVDS 差分对
            sig['is_diff_p'] = True
    else:
        # 普通信号 或 没有配对成功的伪差分信号
        sig['is_diff_p'] = False

    processed_signals.append(sig)

# 4. 核心四级精准排序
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

    # 根据输入/输出来决定电气特性
    if sig['is_diff_p']:
        # 差分对 P 端约束，自动切换 IOSTANDARD 为 LVDS33_E
        if sig['direction'] == 'I':
            constraint = f"set_pin_assignment\t{signal_part}\t{{ {pin_part} IOSTANDARD = LVDS33_E; PULLTYPE = NONE; }}"
        else:
            constraint = f"set_pin_assignment\t{signal_part}\t{{ {pin_part} IOSTANDARD = LVDS33_E; DRIVESTRENGTH = 8; PULLTYPE = NONE; }}"
    else:
        # 普通单端信号约束 (LVCMOS33)
        if sig['direction'] == 'I':
            constraint = f"set_pin_assignment\t{signal_part}\t{{ {pin_part} IOSTANDARD = LVCMOS33; PULLTYPE = NONE; }}"
        else:
            constraint = f"set_pin_assignment\t{signal_part}\t{{ {pin_part} IOSTANDARD = LVCMOS33; DRIVESTRENGTH = 8; PULLTYPE = NONE; }}"

    print(constraint)

# 6. 关闭连接
conn.close()