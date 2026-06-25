"""
坐标转换器
=========
封装常用坐标系变换，供测试框架调用。

支持的坐标系:
  - WGS84 (EPSG:4326)           GPS 原始坐标
  - CGCS2000 (EPSG:4490)        中国大地坐标系 2000
  - GCJ02 (火星坐标系)            中国地图服务加密坐标
  - BD09 (百度坐标系)            百度地图坐标
  - UTM (WGS84 投影)             通用横轴墨卡托
  - Gauss-Krüger (3°/6°带)      中国测绘常用投影

用法:
    from coordinate_converter import convert, CoordinateSystem

    result = convert(lat=22.5431, lon=113.9408,
                     from_sys=CoordinateSystem.WGS84,
                     to_sys=CoordinateSystem.GCJ02)
"""
from dataclasses import dataclass
from enum import Enum, auto
import math

import pyproj

# pyproj 版本兼容: 3.x+ 用 Transformer, 旧版用 transform
IS_PROJ3 = hasattr(pyproj, 'Transformer')


class CoordinateSystem(Enum):
    """坐标系枚举"""
    WGS84 = auto()       # GPS/国际标准
    CGCS2000 = auto()    # 中国大地坐标系 2000
    GCJ02 = auto()       # 火星坐标系 (国测局加密)
    BD09 = auto()        # 百度坐标系 (GCJ02 再加密)
    UTM = auto()         # 通用横轴墨卡托 (带号自动)
    GK3 = auto()         # 高斯-克吕格 3° 带
    GK6 = auto()         # 高斯-克吕格 6° 带


@dataclass
class ConvertResult:
    """坐标转换结果"""
    lat: float           # 纬度 (十进制度) / 北向 (米, 投影坐标)
    lon: float           # 经度 (十进制度) / 东向 (米, 投影坐标)
    from_sys: CoordinateSystem
    to_sys: CoordinateSystem
    metadata: dict = None  # 额外信息 (如投影带号)

    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


# ══════════════════════════════════════════════════════════
#  WGS84 ↔ CGCS2000
# ══════════════════════════════════════════════════════════

def _wgs84_to_cgcs2000(lat: float, lon: float) -> tuple[float, float]:
    """WGS84 → CGCS2000 (使用 EPSG 变换)"""
    if IS_PROJ3:
        transformer = pyproj.Transformer.from_crs(
            "EPSG:4326", "EPSG:4490", always_xy=True
        )
        x, y = transformer.transform(lon, lat)
    else:
        x, y = pyproj.transform("EPSG:4326", "EPSG:4490", lon, lat)
    return y, x


def _cgcs2000_to_wgs84(lat: float, lon: float) -> tuple[float, float]:
    """CGCS2000 → WGS84"""
    if IS_PROJ3:
        transformer = pyproj.Transformer.from_crs(
            "EPSG:4490", "EPSG:4326", always_xy=True
        )
        x, y = transformer.transform(lon, lat)
    else:
        x, y = pyproj.transform("EPSG:4490", "EPSG:4326", lon, lat)
    return y, x


# ══════════════════════════════════════════════════════════
#  WGS84 ↔ GCJ02 (火星坐标系)
#  算法来源: 公开的国测局 GCJ-02 加密算法
# ══════════════════════════════════════════════════════════

# 椭球参数 (WGS84)
_ELLIPSOID_A = 6378245.0       # 长半轴
_ELLIPSOID_EE = 0.00669342162296594323  # 偏心率平方


def _out_of_china(lat: float, lon: float) -> bool:
    """判断坐标是否在中国境外 (境外不加密)"""
    return not (72.004 <= lon <= 137.8347 and 0.8293 <= lat <= 55.8271)


def _transform_lat(x: float, y: float) -> float:
    ret = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
    ret += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    ret += (20.0 * math.sin(y * math.pi) + 40.0 * math.sin(y / 3.0 * math.pi)) * 2.0 / 3.0
    ret += (160.0 * math.sin(y / 12.0 * math.pi) + 320.0 * math.sin(y * math.pi / 30.0)) * 2.0 / 3.0
    return ret


def _transform_lon(x: float, y: float) -> float:
    ret = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
    ret += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    ret += (20.0 * math.sin(x * math.pi) + 40.0 * math.sin(x / 3.0 * math.pi)) * 2.0 / 3.0
    ret += (150.0 * math.sin(x / 12.0 * math.pi) + 300.0 * math.sin(x / 30.0 * math.pi)) * 2.0 / 3.0
    return ret


def _wgs84_to_gcj02(lat: float, lon: float) -> tuple[float, float]:
    """WGS84 → GCJ02"""
    if _out_of_china(lat, lon):
        return lat, lon

    dlat = _transform_lat(lon - 105.0, lat - 35.0)
    dlon = _transform_lon(lon - 105.0, lat - 35.0)
    radlat = lat / 180.0 * math.pi
    magic = 1.0 - _ELLIPSOID_EE * math.sin(radlat) ** 2
    sqrtmagic = math.sqrt(magic)
    dlat = (dlat * 180.0) / ((_ELLIPSOID_A * (1.0 - _ELLIPSOID_EE)) / (magic * sqrtmagic) * math.pi)
    dlon = (dlon * 180.0) / (_ELLIPSOID_A / sqrtmagic * math.cos(radlat) * math.pi)
    return lat + dlat, lon + dlon


def _gcj02_to_wgs84(lat: float, lon: float) -> tuple[float, float]:
    """GCJ02 → WGS84 (迭代法, 精度 < 0.0000001°)"""
    if _out_of_china(lat, lon):
        return lat, lon

    # 用牛顿迭代法求逆
    wgs_lat, wgs_lon = lat, lon
    for _ in range(10):
        gcj_lat, gcj_lon = _wgs84_to_gcj02(wgs_lat, wgs_lon)
        dlat = gcj_lat - lat
        dlon = gcj_lon - lon
        if abs(dlat) < 1e-12 and abs(dlon) < 1e-12:
            break
        wgs_lat -= dlat
        wgs_lon -= dlon
    return wgs_lat, wgs_lon


# ══════════════════════════════════════════════════════════
#  GCJ02 ↔ BD09 (百度坐标系)
# ══════════════════════════════════════════════════════════

_BD09_X_PI = math.pi * 3000.0 / 180.0


def _gcj02_to_bd09(lat: float, lon: float) -> tuple[float, float]:
    """GCJ02 → BD09"""
    z = math.sqrt(lon * lon + lat * lat) + 0.00002 * math.sin(lat * _BD09_X_PI)
    theta = math.atan2(lat, lon) + 0.000003 * math.cos(lon * _BD09_X_PI)
    bd_lon = z * math.cos(theta) + 0.0065
    bd_lat = z * math.sin(theta) + 0.006
    return bd_lat, bd_lon


def _bd09_to_gcj02(lat: float, lon: float) -> tuple[float, float]:
    """BD09 → GCJ02"""
    x = lon - 0.0065
    y = lat - 0.006
    z = math.sqrt(x * x + y * y) - 0.00002 * math.sin(y * _BD09_X_PI)
    theta = math.atan2(y, x) - 0.000003 * math.cos(x * _BD09_X_PI)
    gcj_lon = z * math.cos(theta)
    gcj_lat = z * math.sin(theta)
    return gcj_lat, gcj_lon


# ══════════════════════════════════════════════════════════
#  地理坐标 ↔ 高斯-克吕格投影 (CGCS2000 / WGS84)
# ══════════════════════════════════════════════════════════

def _get_utm_zone(lon: float) -> int:
    """根据经度计算 UTM 带号"""
    return int((lon + 180.0) / 6.0) + 1


def _get_gk3_zone(lon: float) -> int:
    """根据经度计算高斯-克吕格 3° 带号 (中国: 24~46)"""
    return int((lon + 1.5) / 3.0)


def _get_gk6_zone(lon: float) -> int:
    """根据经度计算高斯-克吕格 6° 带号 (中国: 13~23)"""
    return int((lon + 6.0) / 6.0)


def _geographic_to_utm(lat: float, lon: float,
                       datum: str = "WGS84") -> tuple[float, float, dict]:
    """地理坐标 → UTM 投影"""
    zone = _get_utm_zone(lon)
    south = lat < 0
    epsg_from = "EPSG:4326"
    # UTM zone EPSG: WGS84 = 326xx (北半球) / 327xx (南半球)
    epsg_to = f"EPSG:{32600 + zone if not south else 32700 + zone}"
    if IS_PROJ3:
        transformer = pyproj.Transformer.from_crs(
            epsg_from, epsg_to, always_xy=True
        )
        easting, northing = transformer.transform(lon, lat)
    else:
        easting, northing = pyproj.transform(epsg_from, epsg_to, lon, lat)
    return northing, easting, {"zone": zone, "south": south, "epsg": epsg_to}


def _utm_to_geographic(northing: float, easting: float,
                       zone: int, south: bool = False) -> tuple[float, float]:
    """UTM 投影 → 地理坐标"""
    epsg_from = f"EPSG:{32600 + zone if not south else 32700 + zone}"
    epsg_to = "EPSG:4326"
    if IS_PROJ3:
        transformer = pyproj.Transformer.from_crs(
            epsg_from, epsg_to, always_xy=True
        )
        lon, lat = transformer.transform(easting, northing)
    else:
        lon, lat = pyproj.transform(epsg_from, epsg_to, easting, northing)
    return lat, lon


def _geographic_to_gk3(lat: float, lon: float,
                       datum_epsg: str = "EPSG:4490") -> tuple[float, float, dict]:
    """地理坐标 → 高斯-克吕格 3° 带投影"""
    zone = _get_gk3_zone(lon)
    central_meridian = zone * 3.0
    # 使用 pyproj 自定义投影字符串: 横轴墨卡托, 3°带, CM=中央子午线
    proj_str = (
        f"+proj=tmerc +lat_0=0 +lon_0={central_meridian} "
        f"+k=1 +x_0={zone}500000 +y_0=0 "
        f"+ellps=GRS80 +units=m +no_defs"
    )
    if IS_PROJ3:
        transformer = pyproj.Transformer.from_crs(
            datum_epsg, proj_str, always_xy=True
        )
        easting, northing = transformer.transform(lon, lat)
    else:
        easting, northing = pyproj.transform(datum_epsg, proj_str, lon, lat)
    return northing, easting, {
        "zone": zone,
        "central_meridian": central_meridian,
        "zone_width": 3,
    }


def _gk3_to_geographic(northing: float, easting: float,
                       zone: int,
                       datum_epsg: str = "EPSG:4490") -> tuple[float, float]:
    """高斯-克吕格 3° 带投影 → 地理坐标"""
    central_meridian = zone * 3.0
    proj_str = (
        f"+proj=tmerc +lat_0=0 +lon_0={central_meridian} "
        f"+k=1 +x_0={zone}500000 +y_0=0 "
        f"+ellps=GRS80 +units=m +no_defs"
    )
    if IS_PROJ3:
        transformer = pyproj.Transformer.from_crs(
            proj_str, datum_epsg, always_xy=True
        )
        lon, lat = transformer.transform(easting, northing)
    else:
        lon, lat = pyproj.transform(proj_str, datum_epsg, easting, northing)
    return lat, lon


# ══════════════════════════════════════════════════════════
#  统一转换入口
# ══════════════════════════════════════════════════════════

# (from, to) → 转换函数
_CONVERTERS = {
    # WGS84 ↔ CGCS2000
    (CoordinateSystem.WGS84, CoordinateSystem.CGCS2000): _wgs84_to_cgcs2000,
    (CoordinateSystem.CGCS2000, CoordinateSystem.WGS84): _cgcs2000_to_wgs84,
    # WGS84 ↔ GCJ02
    (CoordinateSystem.WGS84, CoordinateSystem.GCJ02): _wgs84_to_gcj02,
    (CoordinateSystem.GCJ02, CoordinateSystem.WGS84): _gcj02_to_wgs84,
    # GCJ02 ↔ BD09
    (CoordinateSystem.GCJ02, CoordinateSystem.BD09): _gcj02_to_bd09,
    (CoordinateSystem.BD09, CoordinateSystem.GCJ02): _bd09_to_gcj02,
}


def convert(lat: float, lon: float,
            from_sys: CoordinateSystem,
            to_sys: CoordinateSystem,
            metadata: dict = None) -> ConvertResult:
    """
    坐标转换统一入口

    Args:
        lat: 纬度 (十进制度, WGS84/GCJ02/BD09)
             或 北向坐标 (米, UTM/GK 投影)
        lon: 经度 (十进制度)
             或 东向坐标 (米, UTM/GK 投影)
        from_sys: 源坐标系
        to_sys: 目标坐标系
        metadata: 投影参数 (如 {'zone': 49, 'south': False})

    Returns:
        ConvertResult 包含转换后的坐标和元信息

    Raises:
        ValueError: 不支持的坐标系组合
    """
    result_meta = {}

    # ── 同坐标系直接返回 ──
    if from_sys == to_sys:
        return ConvertResult(lat, lon, from_sys, to_sys, result_meta)

    # ── WGS84 ↔ BD09 组合转换 (经 GCJ02) ──
    if from_sys == CoordinateSystem.WGS84 and to_sys == CoordinateSystem.BD09:
        gcj_lat, gcj_lon = _wgs84_to_gcj02(lat, lon)
        bd_lat, bd_lon = _gcj02_to_bd09(gcj_lat, gcj_lon)
        return ConvertResult(bd_lat, bd_lon, from_sys, to_sys, result_meta)
    if from_sys == CoordinateSystem.BD09 and to_sys == CoordinateSystem.WGS84:
        gcj_lat, gcj_lon = _bd09_to_gcj02(lat, lon)
        wgs_lat, wgs_lon = _gcj02_to_wgs84(gcj_lat, gcj_lon)
        return ConvertResult(wgs_lat, wgs_lon, from_sys, to_sys, result_meta)

    # ── 地理坐标系互转 ──
    key = (from_sys, to_sys)
    if key in _CONVERTERS:
        new_lat, new_lon = _CONVERTERS[key](lat, lon)
        return ConvertResult(new_lat, new_lon, from_sys, to_sys, result_meta)

    # ── WGS84 → UTM ──
    if from_sys == CoordinateSystem.WGS84 and to_sys == CoordinateSystem.UTM:
        northing, easting, meta = _geographic_to_utm(lat, lon)
        return ConvertResult(northing, easting, from_sys, to_sys, meta)

    # ── UTM → WGS84 ──
    if from_sys == CoordinateSystem.UTM and to_sys == CoordinateSystem.WGS84:
        zone = (metadata or {}).get("zone")
        south = (metadata or {}).get("south", False)
        if zone is None:
            raise ValueError("UTM→WGS84 需要指定 zone 参数: metadata={'zone': 49}")
        new_lat, new_lon = _utm_to_geographic(lat, lon, zone, south)
        return ConvertResult(new_lat, new_lon, from_sys, to_sys, {"zone": zone, "south": south})

    # ── CGCS2000 → GK3 ──
    if from_sys in (CoordinateSystem.CGCS2000, CoordinateSystem.WGS84) \
       and to_sys == CoordinateSystem.GK3:
        epsg = "EPSG:4490" if from_sys == CoordinateSystem.CGCS2000 else "EPSG:4326"
        northing, easting, meta = _geographic_to_gk3(lat, lon, epsg)
        return ConvertResult(northing, easting, from_sys, to_sys, meta)

    # ── GK3 → CGCS2000 ──
    if to_sys in (CoordinateSystem.CGCS2000, CoordinateSystem.WGS84) \
       and from_sys == CoordinateSystem.GK3:
        epsg = "EPSG:4490" if to_sys == CoordinateSystem.CGCS2000 else "EPSG:4326"
        zone = (metadata or {}).get("zone")
        if zone is None:
            raise ValueError("GK3→地理坐标 需要指定 zone 参数")
        new_lat, new_lon = _gk3_to_geographic(lat, lon, zone, epsg)
        return ConvertResult(new_lat, new_lon, from_sys, to_sys, {"zone": zone})

    raise ValueError(f"不支持的转换: {from_sys.name} → {to_sys.name}")


def round_trip(lat: float, lon: float,
               sys_a: CoordinateSystem,
               sys_b: CoordinateSystem,
               metadata: dict = None,
               tolerance_m: float = 0.01) -> dict:
    """
    往返转换测试: A→B→A, 返回误差

    Args:
        tolerance_m: 容许误差 (米), 默认 0.01m = 1cm

    Returns:
        {'delta_m': ..., 'pass': bool, ...}
    """
    # A → B
    ab = convert(lat, lon, sys_a, sys_b, metadata)
    # B → A
    ba = convert(ab.lat, ab.lon, sys_b, sys_a, ab.metadata)

    dlat = ba.lat - lat
    dlon = ba.lon - lon
    # 1° ≈ 111320m (纬度方向)
    delta_m = math.sqrt((dlat * 111320) ** 2 +
                         (dlon * 111320 * math.cos(math.radians(lat))) ** 2)

    return {
        "original_lat": lat, "original_lon": lon,
        "returned_lat": ba.lat, "returned_lon": ba.lon,
        "delta_lat": dlat, "delta_lon": dlon,
        "delta_m": delta_m,
        "pass": delta_m < tolerance_m,
    }


# ══════════════════════════════════════════════════════════
#  便捷函数
# ══════════════════════════════════════════════════════════

def wgs84_to_gcj02(lat: float, lon: float) -> tuple[float, float]:
    """WGS84 → 火星坐标 (纯 Python, 离线可用)"""
    return _wgs84_to_gcj02(lat, lon)


def gcj02_to_wgs84(lat: float, lon: float) -> tuple[float, float]:
    """火星坐标 → WGS84"""
    return _gcj02_to_wgs84(lat, lon)


def gcj02_to_bd09(lat: float, lon: float) -> tuple[float, float]:
    """火星坐标 → 百度坐标"""
    return _gcj02_to_bd09(lat, lon)


def bd09_to_gcj02(lat: float, lon: float) -> tuple[float, float]:
    """百度坐标 → 火星坐标"""
    return _bd09_to_gcj02(lat, lon)
