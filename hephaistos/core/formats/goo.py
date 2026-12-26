"""ELEGOO GOO (V3.0) dosya formatı — okuma ve yazma.

Biçim (big-endian):
    Başlık  → küçük önizleme (116×116 RGB565) + 0x0D0A → büyük önizleme (290×290 RGB565) + 0x0D0A
            → baskı parametreleri → katmanlar (tanım + RLE veri + 0x0D0A) → dosya sonu işareti.

Katman verisi: 0x55 sihirli bayt, RLE parçaları, son bayt kontrol toplamı (~sum & 0xFF).
RLE parça başlığı (ilk bayt):
    bit 7-6  tür : 00 = siyah (0x00), 11 = beyaz (0xFF), 01 = gri (değer sonraki bayt),
                   10 = önceki değere göre fark (bit 5-4 alt tür, bit 3-0 fark)
    bit 5-4  uzunluk bayt sayısı (00/01/10/11 → 4/12/20/28 bit uzunluk)
    bit 3-0  uzunluğun en düşük 4 biti; ek baytlar büyükten küçüğe, 4 bit sola kaydırılmış.

Referans dosyalarla doğrulandı: `3D print/Dilimlenmiş/*.goo` (Voxeldance Tango 4.0.24).
Not: gri (01) ve fark (10) parçaları referans dosyalarda yok (AA kapalı); bu yollar belirtime
göre yazıldı ve yalnızca kendi kodlayıcımızla tur testinden geçiyor.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from numba import njit

DELIM = b"\x0d\x0a"
MAGIC = bytes.fromhex("07000000444c5000")
LAYER_MAGIC = 0x55
END_MARK = bytes.fromhex("00000007000000444c5000")
SMALL_PREVIEW = (116, 116)
BIG_PREVIEW = (290, 290)


def _s(n: int) -> str:
    return f"{n}s"


# (alan adı, struct biçimi) — dosyadaki sırayla
HEADER_TEXT = [
    ("version", _s(4)), ("magic", _s(8)), ("software_info", _s(32)), ("software_version", _s(24)),
    ("file_time", _s(24)), ("printer_name", _s(32)), ("printer_type", _s(32)), ("profile_name", _s(32)),
    ("anti_aliasing_level", "H"), ("grey_level", "H"), ("blur_level", "H"),
]
HEADER_PARAMS = [
    ("total_layers", "I"), ("x_resolution", "H"), ("y_resolution", "H"),
    ("x_mirror", "?"), ("y_mirror", "?"), ("x_size", "f"), ("y_size", "f"), ("z_size", "f"),
    ("layer_thickness", "f"), ("exposure_time", "f"), ("exposure_delay_mode", "?"),
    ("turn_off_time", "f"), ("bottom_before_lift_time", "f"), ("bottom_after_lift_time", "f"),
    ("bottom_after_retract_time", "f"), ("before_lift_time", "f"), ("after_lift_time", "f"),
    ("after_retract_time", "f"), ("bottom_exposure_time", "f"), ("bottom_layers", "I"),
    ("bottom_lift_distance", "f"), ("bottom_lift_speed", "f"), ("lift_distance", "f"), ("lift_speed", "f"),
    ("bottom_retract_distance", "f"), ("bottom_retract_speed", "f"), ("retract_distance", "f"),
    ("retract_speed", "f"), ("bottom_second_lift_distance", "f"), ("bottom_second_lift_speed", "f"),
    ("second_lift_distance", "f"), ("second_lift_speed", "f"), ("bottom_second_retract_distance", "f"),
    ("bottom_second_retract_speed", "f"), ("second_retract_distance", "f"), ("second_retract_speed", "f"),
    ("bottom_light_pwm", "H"), ("light_pwm", "H"), ("per_layer_setting", "?"),
    ("printing_time", "I"), ("total_volume", "f"), ("total_weight", "f"), ("total_price", "f"),
    ("price_unit", _s(8)), ("layer_content_offset", "I"), ("grey_scale_level", "B"),
    ("transition_layers", "H"),
]
LAYER_DEF = [
    ("pause", "H"), ("pause_position_z", "f"), ("z", "f"), ("exposure_time", "f"),
    ("light_off_time", "f"), ("before_lift_time", "f"), ("after_lift_time", "f"),
    ("after_retract_time", "f"), ("lift_distance", "f"), ("lift_speed", "f"),
    ("second_lift_distance", "f"), ("second_lift_speed", "f"), ("retract_distance", "f"),
    ("retract_speed", "f"), ("second_retract_distance", "f"), ("second_retract_speed", "f"),
    ("light_pwm", "H"),
]


def _fmt(spec) -> struct.Struct:
    return struct.Struct(">" + "".join(f for _, f in spec))


_TEXT_S, _PARAM_S, _LAYER_S = _fmt(HEADER_TEXT), _fmt(HEADER_PARAMS), _fmt(LAYER_DEF)
_PREV_SMALL_BYTES = SMALL_PREVIEW[0] * SMALL_PREVIEW[1] * 2
_PREV_BIG_BYTES = BIG_PREVIEW[0] * BIG_PREVIEW[1] * 2


def _unpack(spec, s: struct.Struct, buf: bytes, off: int) -> tuple[dict, int]:
    vals = s.unpack_from(buf, off)
    return dict(zip((n for n, _ in spec), vals)), off + s.size


def _pack(spec, s: struct.Struct, d: dict) -> bytes:
    return s.pack(*(d[n] for n, _ in spec))


def text(v: bytes) -> str:
    """Sabit uzunluklu bayt alanını metne çevirir (sondaki \\0'lar atılır)."""
    return v.split(b"\0", 1)[0].decode("latin-1")


# ---------------------------------------------------------------- RLE

@njit(cache=True, nogil=True)
def _decode(data, out):
    """data: [0x55, parçalar..., checksum]. out: düz uint8 dizi (boş dizi: yalnız sayılır).
    Döner: (toplam piksel, yanan piksel)."""
    i = 1
    end = data.shape[0] - 1
    pos = 0
    prev = 0
    lit = 0
    n = out.shape[0]
    while i < end:
        b = data[i]
        t = b >> 6
        if t == 2:
            dt = (b >> 4) & 3
            v = b & 0xF
            val = prev + v if dt < 2 else prev - v
            if dt == 1 or dt == 3:
                run = np.int64(data[i + 1])
                i += 2
            else:
                run = np.int64(1)
                i += 1
        else:
            if t == 0:
                val = 0
            elif t == 3:
                val = 255
            else:
                val = np.int64(data[i + 1])
                i += 1
            ls = (b >> 4) & 3
            run = np.int64(b & 0xF)
            if ls == 0:
                i += 1
            elif ls == 1:
                run |= np.int64(data[i + 1]) << 4
                i += 2
            elif ls == 2:
                run |= (np.int64(data[i + 1]) << 12) | (np.int64(data[i + 2]) << 4)
                i += 3
            else:
                run |= (np.int64(data[i + 1]) << 20) | (np.int64(data[i + 2]) << 12) | (np.int64(data[i + 3]) << 4)
                i += 4
        stop = pos + run
        if val != 0:
            lit += run
            out[min(pos, n):min(stop, n)] = val
        pos = stop
        prev = val
    return pos, lit


@njit(cache=True, nogil=True)
def _encode(flat, out):
    """flat: düz uint8 bitmap. out: yeterince büyük tampon. Yazılan bayt sayısını döner."""
    o = 0
    out[o] = 0x55
    o += 1
    n = flat.shape[0]
    i = 0
    while i < n:
        val = flat[i]
        j = i + 1
        while j < n and flat[j] == val and j - i < 0x0FFFFFFF:
            j += 1
        run = j - i
        if val == 0:
            t = 0
        elif val == 255:
            t = 3
        else:
            t = 1
        if run < 0x10:
            ls = 0
        elif run < 0x1000:
            ls = 1
        elif run < 0x100000:
            ls = 2
        else:
            ls = 3
        out[o] = (t << 6) | (ls << 4) | (run & 0xF)
        o += 1
        if t == 1:
            out[o] = val
            o += 1
        if ls == 1:
            out[o] = (run >> 4) & 0xFF
            o += 1
        elif ls == 2:
            out[o] = (run >> 12) & 0xFF
            out[o + 1] = (run >> 4) & 0xFF
            o += 2
        elif ls == 3:
            out[o] = (run >> 20) & 0xFF
            out[o + 1] = (run >> 12) & 0xFF
            out[o + 2] = (run >> 4) & 0xFF
            o += 3
        i = j
    s = 0
    for k in range(1, o):
        s += out[k]
    out[o] = (~s) & 0xFF
    return o + 1


def decode_layer(data: bytes, width: int, height: int) -> np.ndarray:
    """RLE katman verisini (height, width) uint8 bitmap'e çevirir."""
    arr = np.frombuffer(data, dtype=np.uint8)
    if arr.size < 2 or arr[0] != LAYER_MAGIC:
        raise ValueError("geçersiz GOO katman verisi (0x55 yok)")
    out = np.zeros(width * height, dtype=np.uint8)
    written = min(_decode(arr, out)[0], out.size)
    if written != width * height:
        raise ValueError(f"katman piksel sayısı uyuşmuyor: {written} != {width * height}")
    return out.reshape(height, width)


def lit_pixels(data: bytes) -> int:
    """Katmanda yanan (> 0) piksel sayısı — bitmap'i açmadan, yalnız RLE parçalarını toplar."""
    arr = np.frombuffer(data, dtype=np.uint8)
    if arr.size < 2 or arr[0] != LAYER_MAGIC:
        raise ValueError("geçersiz GOO katman verisi (0x55 yok)")
    return int(_decode(arr, np.empty(0, np.uint8))[1])


def encode_layer(bitmap: np.ndarray) -> bytes:
    """(height, width) uint8 bitmap'i GOO RLE katman verisine çevirir."""
    flat = np.ascontiguousarray(bitmap, dtype=np.uint8).ravel()
    # en kötü durum: her piksel ayrı gri parça → 2 bayt/piksel; +baş/son
    out = np.empty(flat.size * 2 + 8, dtype=np.uint8)
    n = _encode(flat, out)
    return out[:n].tobytes()


def checksum_ok(data: bytes) -> bool:
    return (~sum(data[1:-1])) & 0xFF == data[-1]


# ---------------------------------------------------------------- önizleme

def preview_to_rgb(raw: bytes, size: tuple[int, int]) -> np.ndarray:
    """RGB565 (big-endian) önizlemeyi (h, w, 3) uint8 RGB'ye çevirir."""
    v = np.frombuffer(raw, dtype=">u2").reshape(size[1], size[0]).astype(np.uint32)
    r5, g6, b5 = (v >> 11) & 0x1F, (v >> 5) & 0x3F, v & 0x1F
    # bit tekrarı: kayıpsız geri dönüş sağlar
    r = (r5 << 3) | (r5 >> 2)
    g = (g6 << 2) | (g6 >> 4)
    b = (b5 << 3) | (b5 >> 2)
    return np.stack([r, g, b], axis=-1).astype(np.uint8)


def rgb_to_preview(rgb: np.ndarray) -> bytes:
    rgb = rgb.astype(np.uint32)
    v = ((rgb[..., 0] >> 3) << 11) | ((rgb[..., 1] >> 2) << 5) | (rgb[..., 2] >> 3)
    return v.astype(">u2").tobytes()


# ---------------------------------------------------------------- dosya modeli

@dataclass
class GooLayer:
    params: dict
    data: bytes  # ham RLE (0x55 ... checksum)

    def bitmap(self, width: int, height: int) -> np.ndarray:
        return decode_layer(self.data, width, height)


@dataclass
class GooFile:
    header: dict
    small_preview: bytes
    big_preview: bytes
    params: dict
    layers: list[GooLayer] = field(default_factory=list)

    @property
    def width(self) -> int:
        return self.params["x_resolution"]

    @property
    def height(self) -> int:
        return self.params["y_resolution"]

    def layer_bitmap(self, i: int) -> np.ndarray:
        return self.layers[i].bitmap(self.width, self.height)

    @classmethod
    def read(cls, path: str | Path, layers: bool = True) -> "GooFile":
        return cls.from_bytes(Path(path).read_bytes(), layers=layers)

    @classmethod
    def from_bytes(cls, buf: bytes, layers: bool = True) -> "GooFile":
        header, off = _unpack(HEADER_TEXT, _TEXT_S, buf, 0)
        if header["magic"] != MAGIC:
            raise ValueError("GOO sihirli baytları bulunamadı")
        small = buf[off:off + _PREV_SMALL_BYTES]
        off += _PREV_SMALL_BYTES
        if buf[off:off + 2] != DELIM:
            raise ValueError("küçük önizleme sonrası ayırıcı yok")
        off += 2
        big = buf[off:off + _PREV_BIG_BYTES]
        off += _PREV_BIG_BYTES
        if buf[off:off + 2] != DELIM:
            raise ValueError("büyük önizleme sonrası ayırıcı yok")
        off += 2
        params, off = _unpack(HEADER_PARAMS, _PARAM_S, buf, off)
        goo = cls(header, small, big, params)
        if not layers:
            return goo
        off = params["layer_content_offset"]
        for _ in range(params["total_layers"]):
            lp, off = _unpack(LAYER_DEF, _LAYER_S, buf, off)
            if buf[off:off + 2] != DELIM:
                raise ValueError("katman tanımı sonrası ayırıcı yok")
            off += 2
            (size,) = struct.unpack_from(">I", buf, off)
            off += 4
            data = buf[off:off + size]
            off += size
            if buf[off:off + 2] != DELIM:
                raise ValueError("katman verisi sonrası ayırıcı yok")
            off += 2
            goo.layers.append(GooLayer(lp, data))
        if buf[off:] != END_MARK:
            raise ValueError("dosya sonu işareti beklenenden farklı")
        return goo

    def to_bytes(self) -> bytes:
        params = dict(self.params)
        params["total_layers"] = len(self.layers)
        head = (_pack(HEADER_TEXT, _TEXT_S, self.header) + self.small_preview + DELIM
                + self.big_preview + DELIM)
        params["layer_content_offset"] = len(head) + _PARAM_S.size
        parts = [head, _pack(HEADER_PARAMS, _PARAM_S, params)]
        for layer in self.layers:
            parts += [_pack(LAYER_DEF, _LAYER_S, layer.params), DELIM,
                      struct.pack(">I", len(layer.data)), layer.data, DELIM]
        parts.append(END_MARK)
        return b"".join(parts)

    def write(self, path: str | Path) -> None:
        Path(path).write_bytes(self.to_bytes())


def summary(goo: GooFile) -> dict:
    """İnsan okunur başlık özeti."""
    out = {k: (text(v) if isinstance(v, bytes) else v) for k, v in goo.header.items() if k != "magic"}
    out.update({k: (text(v) if isinstance(v, bytes) else v) for k, v in goo.params.items()})
    return out
