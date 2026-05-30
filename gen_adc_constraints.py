import sqlite3
import re

# ====================================================
# 严格匹配规则配置 (Strict Matching Rules)
# ====================================================
# 1. 差分信号严格匹配正则 (仅匹配类似于 EDP_AUX_KM_A_P13 的信号)
# 捕获组1: 基准名 (如 EDP_AUX_KM_A)
# 捕获组2: 极性 (P 或 N)
# 捕获组3: 数字索引 (如 13)
REGEX_DIFF = re.compile(r'^(EDP_AUX_KM_[A-Z]+)_(P|N)(\d+)$')

# 2. 下拉信号严格匹配正则 (仅匹配类似于 CPLD_B_1G_PERST#19 的信号)
# 强制要求以 CPLD_ 开头，包含 _1G_PERST#，并以数字结尾
REGEX_PULLDOWN = re.compile(r'^CPLD_[A-Z]+_1G_PERST#\d+$')
# ====================================================


# 1. 连接数据库
db_path = r'F:\0020_Spacemit\BS01MBK3\Pinmap\pin.db'
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# 2. 执行查询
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

p_keys = set()
n_keys = set()

for row in rows:
    module_name, direction, original_name, processed_name, pin_number = row

    direction = direction.strip()
    pin_str = pin_number.strip() if pin_number else "UNASSIGNED"
    ori_name_strip = original_name.strip()

    adc_signal_name = ""
    sort_base_name = ""
    sort_index = 0
    diff_type = None
    diff_base = ""

    # === 1. 严格判断是否需要 PULLDOWN ===
    # 只有完全符合 REGEX_PULLDOWN 的信号才会返回 True
    needs_pulldown = bool(REGEX_PULLDOWN.match(ori_name_strip))

    # === 2. 严格判断是否为差分对 ===
    diff_match = REGEX_DIFF.match(ori_name_strip)

    if diff_match:
        diff_base = diff_match.group(1) # 例如: EDP_AUX_KM_A
        diff_type = diff_match.group(2) # P 或 N
        index_str = diff_match.group(3) # 例如: 13
        sort_index = int(index_str)
    else:
        index_str = ""

    # 处理名称格式化 (包含 K3 模块的方括号转换)
    if module_name == 'K3':
        prefix = {'I': 'i_', 'O': 'o_', 'B': 'io_'}.get(direction, 'i_')

        if diff_match:
            # 命中：严格差分对
            name_body = diff_base + '_' + diff_type
            if '#' in name_body:
                name_body = name_body.replace('#', '_') + '_n'
            
            verilog_base = prefix + name_body
            verilog_base = verilog_base.replace('__', '_')

            adc_signal_name = f"{verilog_base}[{index_str}]"
            sort_base_name = verilog_base
        else:
            # 未命中差分：按普通 K3 信号处理（提取末尾数字加方括号）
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
                # 完全没有数字的普通 K3 信号
                name_body = ori_name_strip
                if '#' in name_body:
                    name_body = name_body.replace('#', '_') + '_n'
                verilog_base = prefix + name_body
                verilog_base = verilog_base.replace('__', '_')
                
                adc_signal_name = verilog_base
                sort_base_name = verilog_base
    else:
        # 非 K3 模块普通处理
        adc_signal_name = processed_name
        sort_base_name = processed_name
        
        # 仅用于完善四级排序的数字提取
        if not diff_match:
            norm_match = re.search(r'(\d+)$', processed_name.strip())
            if norm_match:
                sort_index = int(norm_match.group(1))

    # 构建单条信号字典
    sig_data = {
        'module': module_name,
        'direction': direction,
        'adc_name': adc_signal_name,
        'pin': pin_str,
        'sort_base': sort_base_name,
        'sort_idx': sort_index,
        'diff_type': diff_type,
        'diff_key': (module_name, direction, diff_base, sort_index) if diff_type else None,
        'needs_pulldown': needs_pulldown
    }

    # 归类 P 端与 N 端
    if diff_type == 'P':
        p_keys.add(sig_data['diff_key'])
    elif diff_type == 'N':
        n_keys.add(sig_data['diff_key'])

    raw_signals.append(sig_data)

# 取交集，确认配对成功的差分组合
valid_diff_keys = p_keys.intersection(n_keys)

# 第二阶段：过滤 N 端并标记 P 端
processed_signals = []
for sig in raw_signals:
    if sig['diff_key'] in valid_diff_keys:
        if sig['diff_type'] == 'N':
            # 过滤 N 端
            continue
        elif sig['diff_type'] == 'P':
            # 标记为 LVDS 差分对
            sig['is_diff_p'] = True
    else:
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
    if sig['module'] != current_module:
        if current_module is not None:
            print()
        print(f"# {sig['module']} 信号")
        current_module = sig['module']

    signal_part = f"{{ {sig['adc_name'].ljust(35)} }}"
    pin_part = f"LOCATION = {sig['pin'].ljust(4)};"

    # 动态获取上下拉状态
    pull_str = "PULLDOWN" if sig['needs_pulldown'] else "NONE"

    # 动态生成电气约束
    if sig['is_diff_p']:
        if sig['direction'] == 'I':
            constraint = f"set_pin_assignment\t{signal_part}\t{{ {pin_part} IOSTANDARD = LVDS33_E; PULLTYPE = {pull_str}; }}"
        else:
            constraint = f"set_pin_assignment\t{signal_part}\t{{ {pin_part} IOSTANDARD = LVDS33_E; DRIVESTRENGTH = 8; PULLTYPE = {pull_str}; }}"
    else:
        if sig['direction'] == 'I':
            constraint = f"set_pin_assignment\t{signal_part}\t{{ {pin_part} IOSTANDARD = LVCMOS33; PULLTYPE = {pull_str}; }}"
        else:
            constraint = f"set_pin_assignment\t{signal_part}\t{{ {pin_part} IOSTANDARD = LVCMOS33; DRIVESTRENGTH = 8; PULLTYPE = {pull_str}; }}"

    print(constraint)

# 6. 关闭连接
conn.close()