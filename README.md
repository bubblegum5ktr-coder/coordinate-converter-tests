# Coordinate Conversion Test Framework · 坐标转换测试框架

A pytest-based test framework for validating coordinate transformations — WGS84, CGCS2000, GCJ02, BD09, UTM, and Gauss-Krüger projections. Designed for testing GNSS/GIS software without relying on external reference services.

基于 pytest 的坐标转换验证框架，覆盖 WGS84、CGCS2000、GCJ02、BD09、UTM、高斯-克吕格投影。用于测试 GNSS/GIS 软件的坐标转换正确性。

## Features · 功能

- **6 coordinate systems**: WGS84, CGCS2000, GCJ02 (Mars), BD09 (Baidu), UTM, Gauss-Krüger 3°/6°
- **85 automated tests**: round-trip precision, known-point comparison, edge cases, zone calculation
- **CSV-driven test data**: swap `samples/*.csv` with real control point data — no code changes needed
- **Self-consistency verification**: A→B→A round-trip error measured in millimeters
- **Boundary safety**: poles, equator, dateline, zone boundaries — all tested for crash-free behavior

---

- **6 种坐标系**: WGS84、CGCS2000、GCJ02（火星）、BD09（百度）、UTM、高斯-克吕格 3°/6° 带
- **85 条自动化测试**: 往返精度、已知点对比、边界测试、带号计算
- **CSV 驱动测试数据**: 替换 `samples/*.csv` 就能换真实控制点，无需改代码
- **自洽性验证**: A→B→A 往返误差精确到毫米
- **边界安全**: 极地、赤道、日界线、换带边界全部验证不崩溃

## Quick Start · 快速开始

```bash
# Run all 85 tests
python -m pytest test_coordinate_converter.py -v

# Run the demo
python demo.py
```

## Project Structure · 项目结构

```
coordinate-converter-tests/
├── coordinate_converter.py      # Core: coordinate transformation engine
├── test_coordinate_converter.py # pytest suite (85 tests · 条测试)
├── demo.py                      # Guided demo script
├── samples/                     # Test data (CSV files · 测试数据)
│   ├── test_points.csv              # General test points · 通用测试点
│   ├── cgcs2000_control_points.csv  # CGCS2000 control points · 控制点
│   └── gcj02_known_offsets.csv      # GCJ02 known offsets · 已知偏移
├── reports/                     # Test report output
└── README.md
```

## Supported Coordinate Systems · 支持的坐标系

| System · 坐标系 | Description · 说明 | Implementation · 实现 |
|----------------|---------------------|----------------------|
| WGS84 (EPSG:4326) | GPS / global standard · GPS全球标准 | — |
| CGCS2000 (EPSG:4490) | China geodetic datum · 中国大地坐标系2000 | pyproj |
| GCJ02 | Mars coordinates (Amap/Tencent) · 火星坐标系（高德/腾讯） | Pure Python |
| BD09 | Baidu coordinates · 百度坐标系 | Pure Python |
| UTM | Universal Transverse Mercator · 通用横轴墨卡托 | pyproj |
| GK3 | Gauss-Krüger 3° zone · 高斯-克吕格 3° 带 | pyproj |

## Testing Methodology · 测试方法

### Round-Trip Test · 往返测试 (80 tests)

Convert A → B → A and measure the return error. If the transform is correct, you should land back at the starting point.

```
WGS84 → GCJ02 → WGS84:  return error < 0.01m  ✓
WGS84 → UTM → WGS84:    return error < 0.05m  ✓
GCJ02 → BD09 → GCJ02:   return error < 0.15m  ✓ (BD09 uses approximate inverse)
```

This is a **self-consistency test** — it verifies the algorithm has no bugs, but does NOT validate against authoritative reference data.

### Known-Point Comparison · 已知点对比 (5 tests)

Compares conversion output against published reference values from `samples/*.csv`. These test that the converter produces the correct output for a given input.

### Edge Cases · 边界测试 (15 tests)

Poles, equator, international date line, zone boundaries — ensures no crashes and reasonable output.

## Known Limitation · 已知限制

**The current test data in `samples/` uses approximate reference values, NOT authoritative survey-grade control points.**

目前的 `samples/` 测试数据使用的是近似参考值，并非测绘级权威控制点数据。

| CSV File · 文件 | Status · 状态 |
|-----------------|---------------|
| `cgcs2000_control_points.csv` | WGS84 and CGCS2000 columns contain **identical values** — the real offset (~1m in China) is not reflected. 两列坐标值相同，未体现真实差异。 |
| `gcj02_known_offsets.csv` | Reference values are **web approximations** — suitable for algorithm sanity checks, not accuracy validation. 参考值为网上公开近似值，仅用于算法正确性验证。 |
| `test_points.csv` | Used only for round-trip tests — no external ground truth. 仅用于往返自洽测试，无外部基准。 |

**To upgrade to real validation**, replace the CSV files with authoritative control point data (e.g., from the National Administration of Surveying, or company CORS station records). The test code requires no changes — just swap the CSV files.

**升级为真实验证**: 用权威控制点数据替换 CSV 文件即可（如国家测绘地理信息局控制点成果表，或公司 CORS 站记录）。测试代码无需任何修改。

## Programmatic Usage · 编程调用

```python
from coordinate_converter import convert, round_trip, CoordinateSystem

# Single conversion: WGS84 → GCJ02
result = convert(22.5431, 113.9408,
                 CoordinateSystem.WGS84, CoordinateSystem.GCJ02)
print(f"GCJ02: {result.lat:.6f}, {result.lon:.6f}")

# WGS84 → UTM (auto zone detection)
result = convert(22.5431, 113.9408,
                 CoordinateSystem.WGS84, CoordinateSystem.UTM)
print(f"UTM zone {result.metadata['zone']}: E={result.lon:.1f}, N={result.lat:.1f}")

# Round-trip precision test
r = round_trip(22.5431, 113.9408,
               CoordinateSystem.WGS84, CoordinateSystem.CGCS2000)
print(f"Return error: {r['delta_m']*1000:.2f}mm")
```

### Convenience Functions · 便捷函数

```python
from coordinate_converter import (
    wgs84_to_gcj02,   # WGS84 → 火星坐标
    gcj02_to_wgs84,   # 火星坐标 → WGS84
    gcj02_to_bd09,    # 火星坐标 → 百度坐标
    bd09_to_gcj02,    # 百度坐标 → 火星坐标
)
```

## Test Data Format · 测试数据格式

All test data is stored in `samples/` as CSV files. To add or replace test points, edit the CSV in Excel/WPS or any text editor.

### `test_points.csv`

| Column · 列名 | Type · 类型 | Description · 说明 |
|--------|------|------|
| `name` | string | Descriptive name · 点位描述 |
| `lat` | float | WGS84 latitude · 纬度 |
| `lon` | float | WGS84 longitude · 经度 |
| `region` | string | Geographic region (optional) · 地理区域（可选） |

### `cgcs2000_control_points.csv`

| Column | Type | Description |
|--------|------|-------------|
| `name` | string | Station name · 站名 |
| `wgs84_lat` | float | WGS84 latitude · WGS84纬度 |
| `wgs84_lon` | float | WGS84 longitude · WGS84经度 |
| `cgcs2000_lat` | float | CGCS2000 latitude · CGCS2000纬度 |
| `cgcs2000_lon` | float | CGCS2000 longitude · CGCS2000经度 |
| `source` | string | Data provenance · 数据来源 |

### `gcj02_known_offsets.csv`

| Column | Type | Description |
|--------|------|-------------|
| `name` | string | Location name · 位置描述 |
| `wgs84_lat` / `wgs84_lon` | float | WGS84 input · WGS84输入 |
| `gcj02_lat` / `gcj02_lon` | float | Expected GCJ02 output · 期望GCJ02输出 |
| `tolerance_deg` | float | Allowed deviation in degrees · 容许偏差（度） |
| `note` | string | Data quality note · 数据质量备注 |

## Requirements · 依赖

- Python 3.10+
- [pyproj](https://pypi.org/project/pyproj/) — 坐标系投影转换库（`pip install pyproj`）
- pytest — 测试框架（`pip install pytest`）

---

## Contributors · 贡献者

- [bubblegum5ktr-coder](https://github.com/bubblegum5ktr-coder)
