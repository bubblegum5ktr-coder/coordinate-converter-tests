"""
坐标转换 API 测试框架
====================
测试坐标转换的精度、往返一致性、边界健壮性。

测试数据从 samples/ 目录下的 CSV 文件加载:
  - samples/test_points.csv           通用测试点
  - samples/cgcs2000_control_points.csv  CGCS2000 控制点
  - samples/gcj02_known_offsets.csv     GCJ02 已知偏移

换成真实控制点数据时, 只需替换 CSV 文件即可, 不用改测试代码。
"""
import csv
import math
import os
import pytest

from coordinate_converter import (
    CoordinateSystem, ConvertResult, convert, round_trip,
    wgs84_to_gcj02, gcj02_to_wgs84, gcj02_to_bd09, bd09_to_gcj02,
    _out_of_china, _get_gk3_zone, _get_gk6_zone, _get_utm_zone,
)

# ── 数据文件路径 ──
_SAMPLES_DIR = os.path.join(os.path.dirname(__file__), "samples")


def _load_csv(filename: str) -> list[dict]:
    """读取 samples/ 下的 CSV, 返回 dict 列表"""
    filepath = os.path.join(_SAMPLES_DIR, filename)
    with open(filepath, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


# ════════════════════════════════════════════════════════
#  从 CSV 加载测试数据
# ════════════════════════════════════════════════════════

def _load_test_points():
    """通用测试点 → [(name, lat, lon), ...]"""
    rows = _load_csv("test_points.csv")
    return [(r["name"], float(r["lat"]), float(r["lon"])) for r in rows]


def _load_cgcs2000_points():
    """CGCS2000 控制点 → [(name, wgs_lat, wgs_lon, cgcs_lat, cgcs_lon), ...]"""
    rows = _load_csv("cgcs2000_control_points.csv")
    return [(r["name"], float(r["wgs84_lat"]), float(r["wgs84_lon"]),
             float(r["cgcs2000_lat"]), float(r["cgcs2000_lon"])) for r in rows]


def _load_gcj02_offsets():
    """GCJ02 已知偏移 → [(name, wgs_lat, wgs_lon, gcj_lat, gcj_lon, tol), ...]"""
    rows = _load_csv("gcj02_known_offsets.csv")
    return [(r["name"], float(r["wgs84_lat"]), float(r["wgs84_lon"]),
             float(r["gcj02_lat"]), float(r["gcj02_lon"]),
             float(r["tolerance_deg"])) for r in rows]


# 模块加载时读取数据 (pytest 参数化需要)
TEST_POINTS = _load_test_points()
CGCS2000_CONTROL_POINTS = _load_cgcs2000_points()
GCJ02_KNOWN_OFFSETS = _load_gcj02_offsets()


# ════════════════════════════════════════════════════════
#  1. 往返测试 — 所有坐标系组合
# ════════════════════════════════════════════════════════

# 往返测试对: (系统A, 系统B, 允许最大误差_米)
ROUND_TRIP_PAIRS = [
    (CoordinateSystem.WGS84, CoordinateSystem.GCJ02, 0.01),
    (CoordinateSystem.WGS84, CoordinateSystem.CGCS2000, 0.01),
    (CoordinateSystem.GCJ02, CoordinateSystem.BD09, 0.1),      # BD09算法为近似逆向,精度~5cm
    (CoordinateSystem.WGS84, CoordinateSystem.UTM, 0.05),
    (CoordinateSystem.WGS84, CoordinateSystem.GK3, 0.05),
    (CoordinateSystem.CGCS2000, CoordinateSystem.GK3, 0.05),
]


class TestRoundTrip:
    """往返测试: A→B→A"""

    @pytest.mark.parametrize("sys_a,sys_b,tolerance_m", ROUND_TRIP_PAIRS)
    @pytest.mark.parametrize("name,lat,lon", TEST_POINTS[:5])
    def test_round_trip(self, name, lat, lon, sys_a, sys_b, tolerance_m):
        """每个点, 每种坐标系对, 往返误差应在容许范围内"""
        result = round_trip(lat, lon, sys_a, sys_b, tolerance_m=tolerance_m)
        assert result["pass"], (
            f"{name}: {sys_a.name}→{sys_b.name}→{sys_a.name} "
            f"往返误差 {result['delta_m']*1000:.2f}mm "
            f"(容许 {tolerance_m*1000:.0f}mm)\n"
            f"  原始: ({lat:.7f}, {lon:.7f})\n"
            f"  返回: ({result['returned_lat']:.7f}, {result['returned_lon']:.7f})"
        )

    @pytest.mark.parametrize("name,lat,lon", TEST_POINTS)
    def test_wgs84_gcj02_round_trip_precision(self, name, lat, lon):
        """WGS84↔GCJ02 往返精度应在亚毫米级"""
        r = round_trip(lat, lon, CoordinateSystem.WGS84, CoordinateSystem.GCJ02)
        assert r["delta_m"] < 0.001, f"{name}: 往返误差 {r['delta_m']*1e6:.1f}μm"

    @pytest.mark.parametrize("name,lat,lon", TEST_POINTS)
    def test_gcj02_bd09_round_trip_precision(self, name, lat, lon):
        """GCJ02↔BD09 往返精度应在 15cm 内 (算法为近似逆向)"""
        gcj_lat, gcj_lon = wgs84_to_gcj02(lat, lon)
        r = round_trip(gcj_lat, gcj_lon,
                       CoordinateSystem.GCJ02, CoordinateSystem.BD09,
                       tolerance_m=0.15)
        assert r["pass"], f"{name}: 往返误差 {r['delta_m']*100:.1f}cm"


# ════════════════════════════════════════════════════════
#  2. 已知点对比测试
# ════════════════════════════════════════════════════════

class TestKnownPoints:
    """与公开控制点 / 已知偏移对比"""

    @pytest.mark.parametrize("desc,wgs_lat,wgs_lon,gcj_lat,gcj_lon,tol", GCJ02_KNOWN_OFFSETS)
    def test_gcj02_offset(self, desc, wgs_lat, wgs_lon, gcj_lat, gcj_lon, tol):
        """WGS84→GCJ02 偏移量应与公开数据一致"""
        result = convert(wgs_lat, wgs_lon,
                         CoordinateSystem.WGS84, CoordinateSystem.GCJ02)
        dlat = abs(result.lat - gcj_lat)
        dlon = abs(result.lon - gcj_lon)
        assert dlat < tol, f"{desc}: 纬度偏差 {dlat*3600:.2f}角秒"
        assert dlon < tol, f"{desc}: 经度偏差 {dlon*3600:.2f}角秒"

    @pytest.mark.parametrize("desc,wgs_lat,wgs_lon,cgcs_lat,cgcs_lon",
                             CGCS2000_CONTROL_POINTS)
    def test_cgcs2000_control_point(self, desc, wgs_lat, wgs_lon,
                                     cgcs_lat, cgcs_lon):
        """CGCS2000↔WGS84: 已知控制点验证"""
        result = convert(wgs_lat, wgs_lon,
                         CoordinateSystem.WGS84, CoordinateSystem.CGCS2000)
        dlat = abs(result.lat - cgcs_lat)
        dlon = abs(result.lon - cgcs_lon)
        # WGS84 和 CGCS2000 在中国差异 < 1m (~0.00001°)
        assert dlat < 0.00002, (
            f"{desc}: CGCS2000 纬度偏差 {dlat*3600:.4f}角秒 (~{dlat*111320:.2f}m)"
        )
        assert dlon < 0.00002, (
            f"{desc}: CGCS2000 经度偏差 {dlon*3600:.4f}角秒"
        )


# ════════════════════════════════════════════════════════
#  3. 边界测试
# ════════════════════════════════════════════════════════

EDGE_CASES = [
    # (描述, 纬度, 经度, 预期行为)
    ("北极附近", 89.999, 116.0, "不崩溃"),
    ("南极附近", -89.999, 116.0, "不崩溃"),
    ("赤道", 0.0, 116.0, "不崩溃"),
    ("本初子午线", 39.0, 0.0, "不崩溃"),
    ("国际日期变更线", 39.0, 179.999, "不崩溃"),
    ("日期变更线西侧", 39.0, -179.999, "不崩溃"),
    ("零度·零度", 0.0, 0.0, "不崩溃"),
    ("3°带边界", 34.0, 106.5, "正确计算带号"),
    ("6°带边界", 34.0, 105.0, "正确计算带号"),
]


class TestEdgeCases:
    """边界测试: 极值不崩溃, 结果合理"""

    @pytest.mark.parametrize("desc,lat,lon,expected", EDGE_CASES)
    def test_wgs84_to_gcj02_no_crash(self, desc, lat, lon, expected):
        """WGS84→GCJ02 边界点不崩溃"""
        try:
            result = convert(lat, lon, CoordinateSystem.WGS84, CoordinateSystem.GCJ02)
            assert -90 <= result.lat <= 90, f"{desc}: 纬度越界 {result.lat}"
            assert -180 <= result.lon <= 180, f"{desc}: 经度越界 {result.lon}"
        except Exception as e:
            pytest.fail(f"{desc}: 意外崩溃 — {e}")

    @pytest.mark.parametrize("desc,lat,lon,expected", EDGE_CASES[:5])
    def test_projection_no_crash(self, desc, lat, lon, expected):
        """投影变换边界点不崩溃"""
        try:
            result = convert(lat, lon,
                             CoordinateSystem.WGS84, CoordinateSystem.UTM)
            assert isinstance(result.lat, float)
        except Exception as e:
            pytest.fail(f"{desc}: UTM投影崩溃 — {e}")

    def test_out_of_china_detection(self):
        """境外坐标 GCJ02 应不加密 (返回原坐标)"""
        # 伦敦
        assert _out_of_china(51.5074, -0.1278) is True
        # 纽约
        assert _out_of_china(40.7128, -74.0060) is True
        # 东京
        assert _out_of_china(35.6762, 139.6503) is True
        # 北京
        assert _out_of_china(39.9087, 116.3975) is False

    def test_out_of_china_no_encrypt(self):
        """境外坐标 WGS84→GCJ02 应原样返回"""
        # 伦敦
        r = convert(51.5074, -0.1278,
                    CoordinateSystem.WGS84, CoordinateSystem.GCJ02)
        assert r.lat == pytest.approx(51.5074, abs=0.0001)
        assert r.lon == pytest.approx(-0.1278, abs=0.0001)


# ════════════════════════════════════════════════════════
#  4. 投影带号计算
# ════════════════════════════════════════════════════════

class TestZoneCalculation:
    """投影带号计算正确性"""

    def test_utm_zone_beijing(self):
        """北京应在 UTM 50 带"""
        assert _get_utm_zone(116.3975) == 50

    def test_utm_zone_guangzhou(self):
        """广州应在 UTM 49 带"""
        assert _get_utm_zone(113.9408) == 49

    def test_gk3_zone_boundary(self):
        """3° 带号: 106.5° 是 35/36 带边界 (每带差3°)"""
        assert _get_gk3_zone(106.49) == 35  # 106.5° 左侧 → 35带
        assert _get_gk3_zone(106.51) == 36  # 106.5° 右侧 → 36带

    def test_gk6_zone_china(self):
        """6° 带号: 北京 117° → 20带, 乌鲁木齐 87° → 15带"""
        assert _get_gk6_zone(116.3975) == 20
        assert _get_gk6_zone(87.6168) == 15


# ════════════════════════════════════════════════════════
#  5. 转换一致性
# ════════════════════════════════════════════════════════

class TestConsistency:
    """不同路径到达同一目标的误差应在可接受范围"""

    @pytest.mark.parametrize("name,lat,lon", TEST_POINTS[:5])
    def test_wgs84_bd09_via_gcj02(self, name, lat, lon):
        """WGS84→BD09→WGS84 往返误差应在 20cm 内 (两次 GCJ02 转换叠加)"""
        r = round_trip(lat, lon, CoordinateSystem.WGS84, CoordinateSystem.BD09,
                       tolerance_m=0.20)
        assert r["pass"], f"{name}: WGS84→BD09→WGS84 误差 {r['delta_m']*100:.1f}cm"

    def test_wgs84_cgcs2000_near_identical(self):
        """WGS84 ↔ CGCS2000 在中国境内差异极小 (~1m)"""
        r = convert(34.5377, 108.9160,
                    CoordinateSystem.WGS84, CoordinateSystem.CGCS2000)
        dlat = abs(r.lat - 34.5377)
        dlon = abs(r.lon - 108.9160)
        # 差异应 < 1m (~0.00001°)
        assert dlat * 111320 < 2.0, f"WGS84↔CGCS2000 南北偏差 {dlat*111320:.2f}m"
        assert dlon * 111320 * math.cos(math.radians(34.5377)) < 2.0, \
            f"WGS84↔CGCS2000 东西偏差 {dlon*111320*math.cos(math.radians(34.5377)):.2f}m"


# ════════════════════════════════════════════════════════
#  6. ConvertResult 正确性
# ════════════════════════════════════════════════════════

class TestConvertResult:
    """ConvertResult 数据类行为"""

    def test_same_system_returns_identity(self):
        """同坐标系不转换"""
        r = convert(22.5, 113.0,
                    CoordinateSystem.WGS84, CoordinateSystem.WGS84)
        assert r.lat == 22.5
        assert r.lon == 113.0
        assert r.from_sys == r.to_sys

    def test_metadata_returned(self):
        """投影转换应返回带号等元信息"""
        r = convert(34.0, 108.0,
                    CoordinateSystem.WGS84, CoordinateSystem.UTM)
        assert "zone" in r.metadata
        assert isinstance(r.metadata["zone"], int)
