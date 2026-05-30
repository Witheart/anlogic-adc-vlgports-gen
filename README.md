# BS01MBK3 CPLD Pinmap Generator

本项目包含用于 BS01MBK3 系统 CPLD 逻辑设计的自动化脚本。脚本通过读取 SQLite 引脚数据库 (`pin.db`)，自动提取数据并生成 Verilog 顶层端口定义文件及 Anlogic (安路) CPLD 的物理引脚约束文件 (`.adc`)。

## 目录结构

- `gen_vlg_ports.py` - Verilog 端口生成脚本
- `gen_adc_constraints.py` - Anlogic CPLD 约束生成脚本
- `pin.db` - 包含引脚分配信息的 SQLite 数据库 (依赖项，需位于指定路径)

## 环境依赖

- Python 3.x
- sqlite3 (Python 内置)
- re (Python 内置)

## 脚本说明

### 1. 端口生成器 (`gen_vlg_ports.py`)

用于生成 Verilog 顶层模块的端口声明代码。

**主要特性：**

- **自动排除**：跳过未分配方向的引脚，且默认排除了 `K3` 模块相关的引脚。
- **对齐与注释**：代码格式自动对齐，并在每行行末追加了该信号对应的物理位号注释。
- **排序规则**：
  1. 所属模块 (升序)
  2. 端口方向 (`input` -> `output` -> `inout`)
  3. 信号名称 (升序)

**运行方式：**

```bash
python gen_vlg_ports.py > ports.v
```

### 2. 约束生成器 (`gen_adc_constraints.py`)

用于生成适用于 Anlogic TD (Tang Dynasty) 软件的 `.adc` 物理引脚约束文件。

**主要特性：**

- **总线重构**：专门针对 `K3` 模块进行了正则解析，自动识别信号末尾的数字并将其转换为标准的 Verilog 数组格式（如 `name[0]`）。
- **极性规范**：自动识别带 `#` 符号的低电平有效信号，并转换为 `_n` 后缀。
- **严格白名单差分对处理**：
- 通过严格前缀正则（如 `EDP_AUX_KM_...`）精准识别特定差分对。
- 自动过滤 `_N` 端引脚，并在生成的约束中将 `_P` 端引脚的电平标准强制设为 `LVDS33_E`。

- **动态 PULLDOWN 配置**：
- 通过严格正则匹配特定信号（如 `CPLD_..._1G_PERST#`），自动为其分配 `PULLTYPE = PULLDOWN`。

- **基础电气属性绑定**：
- 默认电平标准配置为 `IOSTANDARD = LVCMOS33`。
- 除白名单外的普通信号默认禁用上下拉 `PULLTYPE = NONE`。
- 对 `Output` 和 `Inout` 类型的引脚自动配置 `DRIVESTRENGTH = 8`。

- **精确数字排序**：通过解析后的数字索引进行精确排序，避免了 `[1]`, `[10]`, `[2]` 这种字符串排序错误。

**运行方式：**

```bash
python gen_adc_constraints.py > BS01MBK3_CPLD.adc
```

## 数据库维护规范

脚本依赖于 `F:\0020_Spacemit\BS01MBK3\Pinmap\pin.db` 的数据结构。请确保数据库表 `BS01MBK3-CPLD-Pin` 包含以下核心列：

- `所属模块`：用于代码分组。
- `方向`：必须为 `I` (输入), `O` (输出), 或 `B` (双向)。未连接或电源引脚请使用 `-`。
- `处理方向后名称` / `名称`：原始信号名称。
- `位号`：CPLD 的物理封装管脚号。
- `所属CPLD`：必须为 `1`。

## 注意事项

1. 两份脚本的数据库连接路径均为硬编码 (`r'F:\0020_Spacemit\BS01MBK3\Pinmap\pin.db'`)，如需在其他环境运行，请修改 `db_path` 变量。
2. 约束生成脚本内置了**严格的正则白名单配置区**，如需支持其他前缀的差分信号或下拉信号，请直接在 `gen_adc_constraints.py` 顶部的 `REGEX_DIFF` 和 `REGEX_PULLDOWN` 规则中进行补充。
3. 约束文件脚本不会输出时钟信号的特殊约束，如需配置专用的时钟布线资源，请在生成的 `.adc` 文件基础上进行手动追加。
