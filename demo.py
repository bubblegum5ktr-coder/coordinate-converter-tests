"""
坐标转换测试框架 — 演示脚本
==========================
逐步展示各种坐标系转换和往返精度测试。
"""
from coordinate_converter import convert, round_trip, CoordinateSystem

LAT, LON = 22.5431, 113.9408  # 广州·中海达附近

print("=" * 55)
print("  坐标转换 API 测试框架 — 演示")
print("=" * 55)

# ════════════════════════════════════════════════════════
#  1. WGS84 → 各坐标系
# ════════════════════════════════════════════════════════
print("\n1. WGS84 → 各坐标系")
print("-" * 40)

# GCJ02 (火星坐标)
r = convert(LAT, LON, CoordinateSystem.WGS84, CoordinateSystem.GCJ02)
print(f"  GCJ02 (高德/腾讯):    {r.lat:.6f}, {r.lon:.6f}")

# BD09 (百度坐标)
r = convert(LAT, LON, CoordinateSystem.WGS84, CoordinateSystem.BD09)
print(f"  BD09 (百度地图):      {r.lat:.6f}, {r.lon:.6f}")

# CGCS2000 (中国大地坐标)
r = convert(LAT, LON, CoordinateSystem.WGS84, CoordinateSystem.CGCS2000)
print(f"  CGCS2000 (中国测绘):  {r.lat:.6f}, {r.lon:.6f}")

# UTM 投影
r = convert(LAT, LON, CoordinateSystem.WGS84, CoordinateSystem.UTM)
print(f"  UTM 第{r.metadata['zone']}带:         N={r.lat:.1f}m, E={r.lon:.1f}m")

# GK3 投影
r = convert(LAT, LON, CoordinateSystem.CGCS2000, CoordinateSystem.GK3)
print(f"  GK3° 第{r.metadata['zone']}带:       N={r.lat:.1f}m, E={r.lon:.1f}m")

# ════════════════════════════════════════════════════════
#  2. 往返精度测试
# ════════════════════════════════════════════════════════
print("\n2. 往返精度 (A→B→A, 误差越小越好)")
print("-" * 40)

tests = [
    ("WGS84 ↔ GCJ02", CoordinateSystem.WGS84, CoordinateSystem.GCJ02, 0.01),
    ("WGS84 ↔ CGCS2000", CoordinateSystem.WGS84, CoordinateSystem.CGCS2000, 0.01),
    ("WGS84 ↔ UTM", CoordinateSystem.WGS84, CoordinateSystem.UTM, 0.05),
    ("CGCS2000 ↔ GK3", CoordinateSystem.CGCS2000, CoordinateSystem.GK3, 0.05),
    ("GCJ02 ↔ BD09", CoordinateSystem.GCJ02, CoordinateSystem.BD09, 0.10),
]

for name, a, b, tol in tests:
    r = round_trip(LAT, LON, a, b, tolerance_m=tol)
    status = "✓" if r["pass"] else "✗"
    print(f"  {status} {name}:  {r['delta_m']*1000:.2f}mm (容许 {tol*1000:.0f}mm)")

# ════════════════════════════════════════════════════════
#  3. 边界测试
# ════════════════════════════════════════════════════════
print("\n3. 边界情况")
print("-" * 40)

# 境外坐标不加密
r = convert(51.5074, -0.1278, CoordinateSystem.WGS84, CoordinateSystem.GCJ02)
print(f"  伦敦 (境外): GCJ02 = WGS84 原样返回 → {r.lat:.6f}, {r.lon:.6f}")

r = convert(39.9087, 116.3975, CoordinateSystem.WGS84, CoordinateSystem.GCJ02)
d = ((r.lat - 39.9087)**2 + (r.lon - 116.3975)**2)**0.5 * 111320
print(f"  北京 (境内): GCJ02 有偏移 → 偏约 {d:.0f}m")

# 极地不崩溃
r = convert(89.999, 116.0, CoordinateSystem.WGS84, CoordinateSystem.UTM)
print(f"  北极 UTM:  N={r.lat:.1f}, E={r.lon:.1f} ✓ 不崩溃")

print("\n" + "=" * 55)
print("  演示完成。跑全部 85 条测试:")
print("  python -m pytest test_coordinate_converter.py -v")
print("=" * 55)
