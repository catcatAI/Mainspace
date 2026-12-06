"""Validated color-space transforms with a deterministic CPU reference backend."""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
import math
from typing import Protocol

class ColorTransformError(ValueError): pass
class ColorTransformBudgetExceeded(ColorTransformError): pass

class ColorSpaceId(str, Enum):
    SRGB = "srgb"
    LINEAR_SRGB = "linear-srgb"
    DISPLAY_P3 = "display-p3"
    LINEAR_DISPLAY_P3 = "linear-display-p3"

    @classmethod
    def parse(cls, identifier: str) -> "ColorSpaceId":
        if not isinstance(identifier, str) or not identifier.strip():
            raise ColorTransformError("color-space identifier is required")
        try:
            return {item.value: item for item in cls}[identifier.strip().lower()]
        except KeyError as exc:
            raise ColorTransformError("unsupported color-space identifier") from exc

class AlphaMode(str, Enum):
    STRAIGHT = "straight"
    PREMULTIPLIED = "premultiplied-linear"

@dataclass(frozen=True)
class ColorBuffer:
    width: int
    height: int
    rgba8: bytes
    color_space: ColorSpaceId
    alpha_mode: AlphaMode = AlphaMode.STRAIGHT
    def __post_init__(self):
        for name in ("width", "height"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ColorTransformError(f"{name} must be a positive integer")
        if not isinstance(self.rgba8, bytes):
            raise ColorTransformError("RGBA8 buffer must be immutable bytes")
        if len(self.rgba8) != self.width * self.height * 4:
            raise ColorTransformError("RGBA8 byte count does not match dimensions")
        if not isinstance(self.color_space, ColorSpaceId):
            raise ColorTransformError("color_space must be a validated ColorSpaceId")
        if not isinstance(self.alpha_mode, AlphaMode):
            raise ColorTransformError("alpha_mode must be AlphaMode")

@dataclass(frozen=True)
class ColorTransformLimits:
    max_width: int = 4096
    max_height: int = 4096
    max_pixels: int = 4 * 1024 * 1024
    max_bytes: int = 16 * 1024 * 1024
    max_work_units: int = 100_663_296
    def __post_init__(self):
        for name in ("max_width", "max_height", "max_pixels", "max_bytes", "max_work_units"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 1:
                raise ColorTransformError(f"{name} must be a positive integer")

@dataclass(frozen=True)
class ColorTransformResult:
    buffer: ColorBuffer
    work_units: int
    def __post_init__(self):
        if not isinstance(self.buffer, ColorBuffer):
            raise ColorTransformError("transform result requires ColorBuffer")
        if isinstance(self.work_units, bool) or not isinstance(self.work_units, int) or self.work_units < 0:
            raise ColorTransformError("work_units must be a non-negative integer")

class ColorTransformer(Protocol):
    def transform(self, source: ColorBuffer, destination_space: ColorSpaceId,
                  destination_alpha_mode: AlphaMode, limits: ColorTransformLimits) -> ColorTransformResult: ...

_SRGB_TO_XYZ = (
    (0.4123907992659595, 0.3575843393838780, 0.1804807884018343),
    (0.2126390058715104, 0.7151686787677560, 0.0721923153607337),
    (0.0193308187155918, 0.1191947797946260, 0.9505321522496607),
)
_DISPLAY_P3_TO_XYZ = (
    (0.4865709486482162, 0.2656676931690931, 0.1982172852343625),
    (0.2289745640697488, 0.6917385218365064, 0.0792869140937450),
    (0.0, 0.0451133818589026, 1.0439443689009760),
)
_WORK_UNITS_PER_PIXEL = 24

def _inverse3(m):
    a,b,c=m[0]; d,e,f=m[1]; g,h,i=m[2]
    det=a*(e*i-f*h)-b*(d*i-f*g)+c*(d*h-e*g)
    if abs(det)<1e-15: raise ColorTransformError("color-space matrix is singular")
    inv=1.0/det
    return (((e*i-f*h)*inv,(c*h-b*i)*inv,(b*f-c*e)*inv),
            ((f*g-d*i)*inv,(a*i-c*g)*inv,(c*d-a*f)*inv),
            ((d*h-e*g)*inv,(b*g-a*h)*inv,(a*e-b*d)*inv))

def _matrix(space):
    return _SRGB_TO_XYZ if space in {ColorSpaceId.SRGB,ColorSpaceId.LINEAR_SRGB} else _DISPLAY_P3_TO_XYZ

def _linear(space): return space in {ColorSpaceId.LINEAR_SRGB,ColorSpaceId.LINEAR_DISPLAY_P3}
def _decode(v,space):
    if _linear(space): return v
    return v/12.92 if v<=0.04045 else ((v+0.055)/1.055)**2.4
def _encode(v,space):
    v=min(1.0,max(0.0,v))
    if _linear(space): return v
    return 12.92*v if v<=0.0031308 else 1.055*(v**(1/2.4))-0.055
def _mat_vec(m,v): return tuple(sum(row[i]*v[i] for i in range(3)) for row in m)
def _byte(v): return min(255,max(0,math.floor(v*255.0+0.5)))

class CPUColorTransformer:
    """D65 sRGB/Display-P3 reference; alpha premultiplication occurs in linear light."""
    def transform(self, source, destination_space, destination_alpha_mode, limits):
        if not isinstance(source,ColorBuffer): raise ColorTransformError("source must be ColorBuffer")
        if not isinstance(destination_space,ColorSpaceId): raise ColorTransformError("destination_space must be ColorSpaceId")
        if not isinstance(destination_alpha_mode,AlphaMode): raise ColorTransformError("destination_alpha_mode must be AlphaMode")
        if not isinstance(limits,ColorTransformLimits): raise ColorTransformError("limits must be ColorTransformLimits")
        pixels=source.width*source.height
        if source.width>limits.max_width or source.height>limits.max_height or pixels>limits.max_pixels or len(source.rgba8)>limits.max_bytes:
            raise ColorTransformBudgetExceeded("color transform buffer exceeds dimension/pixel/byte budget")
        if pixels*_WORK_UNITS_PER_PIXEL>limits.max_work_units:
            raise ColorTransformBudgetExceeded("color transform work-unit budget exceeded")
        src_to_xyz=_matrix(source.color_space); xyz_to_dst=_inverse3(_matrix(destination_space))
        matrix=tuple(tuple(sum(xyz_to_dst[r][k]*src_to_xyz[k][c] for k in range(3)) for c in range(3)) for r in range(3))
        output=bytearray(len(source.rgba8))
        for off in range(0,len(source.rgba8),4):
            red,green,blue,alpha_byte=source.rgba8[off:off+4]; alpha=alpha_byte/255.0
            linear=tuple(_decode(c/255.0,source.color_space) for c in (red,green,blue))
            if source.alpha_mode is AlphaMode.PREMULTIPLIED:
                if alpha==0.0:
                    if any(c>1e-9 for c in linear): raise ColorTransformError("zero-alpha premultiplied pixel must have zero RGB")
                    linear=(0.0,0.0,0.0)
                else:
                    if any(c>alpha+1/255.0 for c in linear): raise ColorTransformError("premultiplied linear RGB exceeds alpha")
                    linear=tuple(c/alpha for c in linear)
            converted=tuple(min(1.0,max(0.0,c)) for c in _mat_vec(matrix,linear))
            if destination_alpha_mode is AlphaMode.PREMULTIPLIED:
                converted=tuple(c*alpha for c in converted)
            encoded=tuple(_encode(c,destination_space) for c in converted)
            output[off:off+4]=bytes((_byte(encoded[0]),_byte(encoded[1]),_byte(encoded[2]),alpha_byte))
        return ColorTransformResult(ColorBuffer(source.width,source.height,bytes(output),destination_space,destination_alpha_mode),pixels*_WORK_UNITS_PER_PIXEL)

class ColorTransformService:
    def __init__(self, transformer, *, limits=None):
        if not callable(getattr(transformer,"transform",None)): raise ColorTransformError("transformer must provide transform()")
        if limits is not None and not isinstance(limits,ColorTransformLimits): raise ColorTransformError("limits must be ColorTransformLimits")
        self.transformer=transformer; self.limits=limits or ColorTransformLimits()
    def transform(self,source,destination_space,destination_alpha_mode=AlphaMode.STRAIGHT):
        if not isinstance(source,ColorBuffer): raise ColorTransformError("source must be ColorBuffer")
        if not isinstance(destination_space,ColorSpaceId): raise ColorTransformError("destination_space must be ColorSpaceId")
        if not isinstance(destination_alpha_mode,AlphaMode): raise ColorTransformError("destination_alpha_mode must be AlphaMode")
        pixels=source.width*source.height; size=len(source.rgba8)
        if source.width>self.limits.max_width or source.height>self.limits.max_height or pixels>self.limits.max_pixels or size>self.limits.max_bytes:
            raise ColorTransformBudgetExceeded("color transform buffer exceeds dimension/pixel/byte budget")
        if pixels*_WORK_UNITS_PER_PIXEL>self.limits.max_work_units: raise ColorTransformBudgetExceeded("color transform work-unit budget exceeded")
        try: result=self.transformer.transform(source,destination_space,destination_alpha_mode,self.limits)
        except ColorTransformError: raise
        except Exception as exc: raise ColorTransformError("injected color transformer failed") from exc
        if not isinstance(result,ColorTransformResult): raise ColorTransformError("transformer must return ColorTransformResult")
        out=result.buffer
        if out.width!=source.width or out.height!=source.height or out.color_space is not destination_space or out.alpha_mode is not destination_alpha_mode:
            raise ColorTransformError("transformed buffer metadata does not match request")
        if len(out.rgba8)!=size: raise ColorTransformError("transformed buffer byte count changed")
        if result.work_units>self.limits.max_work_units: raise ColorTransformBudgetExceeded("reported color transform work exceeds budget")
        return result

__all__=["ColorTransformError","ColorTransformBudgetExceeded","ColorSpaceId","AlphaMode","ColorBuffer","ColorTransformLimits","ColorTransformResult","ColorTransformer","CPUColorTransformer","ColorTransformService"]
