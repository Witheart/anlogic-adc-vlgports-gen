import sqlite3

# 1. 连接数据库
db_path = r'F:\0020_Spacemit\BS01MBK3\Pinmap\pin.db'
conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# 2. 执行查询
# 三级排序逻辑：
# 1. 所属模块 (ASC)
# 2. 方向 (自定义: I->O->B)
# 3. 处理方向后名称 (ASC) - 实现相同方向下的自然排序
query = """
SELECT "所属模块", "方向", "处理方向后名称", "位号"
FROM "BS01MBK3-CPLD-Pin"
WHERE "所属CPLD" = '1'
  AND "方向" != '-'
  AND "所属模块" != 'K3'
ORDER BY 
    "所属模块" ASC, 
    CASE "方向" 
        WHEN 'I' THEN 1 
        WHEN 'O' THEN 2 
        WHEN 'B' THEN 3 
        ELSE 4 
    END ASC,
    "处理方向后名称" ASC;
"""

cursor.execute(query)
rows = cursor.fetchall()

# 3. 定义方向映射
dir_map = {
    'I': 'input  wire',
    'O': 'output wire',
    'B': 'inout  wire'
}

# 4. 生成逻辑
current_module = None
current_direction = None

print("// =================================================")
print("// Verilog 端口生成器 (Auto-Generated)")
print("// 注意：生成的内容不含K3相关的引脚")
print("// =================================================\n")

for row in rows:
    module_name, direction, final_name, pin_number = row

    # 逻辑 A：处理模块切换
    if module_name != current_module:
        if current_module is not None:
            print()
        print(f"    // {module_name} 信号==================================")
        current_module = module_name
        current_direction = None

        # 逻辑 B：处理同一模块内的方向切换
    # 如果方向变了，打一个空行，并更新当前方向
    if current_direction is not None and direction != current_direction:
        print()

    current_direction = direction

    # 获取 Verilog 类型
    verilog_type = dir_map.get(direction.strip(), 'input  wire')

    # 格式化输出
    # ljust(35) 可以根据你信号名的最长长度灵活调整
    line = f"    {verilog_type} {final_name.ljust(35)}, // {pin_number}"
    print(line)

# 5. 关闭连接
conn.close()