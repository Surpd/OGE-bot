"""Minimal in-process librsvg/Cairo binding. Input is generated local SVG."""

import ctypes as c
from functools import cache
from pathlib import Path

from PIL import Image


class Viewport(c.Structure):
    _fields_ = [(name, c.c_double) for name in ("x", "y", "width", "height")]


def bind(library, name, result, *arguments):
    function = getattr(library, name)
    function.restype = result
    function.argtypes = arguments
    return function


class Rasterizer:
    def __init__(self) -> None:
        ptr, integer = c.c_void_p, c.c_int
        cairo, svg = c.CDLL("libcairo.so.2"), c.CDLL("librsvg-2.so.2")
        glib, obj = c.CDLL("libglib-2.0.so.0"), c.CDLL("libgobject-2.0.so.0")
        fonts = c.CDLL("libfontconfig.so.1")
        self.add_font = bind(fonts, "FcConfigAppFontAddFile", integer, ptr, c.c_char_p)
        self.create = bind(cairo, "cairo_image_surface_create", ptr, integer, integer, integer)
        self.context = bind(cairo, "cairo_create", ptr, ptr)
        self.context_status = bind(cairo, "cairo_status", integer, ptr)
        self.flush = bind(cairo, "cairo_surface_flush", None, ptr)
        self.data = bind(cairo, "cairo_image_surface_get_data", ptr, ptr)
        self.stride = bind(cairo, "cairo_image_surface_get_stride", integer, ptr)
        self.destroy = bind(cairo, "cairo_destroy", None, ptr)
        self.destroy_surface = bind(cairo, "cairo_surface_destroy", None, ptr)
        self.handle = bind(
            svg, "rsvg_handle_new_from_data", ptr, c.c_char_p, c.c_size_t, c.POINTER(ptr),
        )
        self.render = bind(svg, "rsvg_handle_render_document", integer, ptr, ptr,
                           c.POINTER(Viewport), c.POINTER(ptr))
        self.unref = bind(obj, "g_object_unref", None, ptr)
        self.free_error = bind(glib, "g_error_free", None, ptr)

    def rasterize(self, source: str, width: int, height: int, *, transparent=False) -> Image.Image:
        xml = source.encode()
        error = c.c_void_p()
        handle = self.handle(xml, len(xml), c.byref(error))
        if not handle:
            if error:
                self.free_error(error)
            raise ValueError("Invalid SVG")
        surface = self.create(0 if transparent else 1, width, height)
        context = self.context(surface)
        try:
            if self.context_status(context) or not self.render(
                handle, context, c.byref(Viewport(0, 0, width, height)), c.byref(error)
            ):
                raise ValueError("SVG rasterization failed")
            self.flush(surface)
            stride = self.stride(surface)
            pixels = c.string_at(self.data(surface), height * stride)
            mode, raw = ("RGBa", "BGRa") if transparent else ("RGB", "BGRX")
            image = Image.frombytes(mode, (width, height), pixels, "raw", raw, stride)
            return image.convert("RGBA") if transparent else image
        finally:
            if error:
                self.free_error(error)
            self.destroy(context)
            self.destroy_surface(surface)
            self.unref(handle)


@cache
def rasterizer(fonts: Path) -> Rasterizer:
    renderer = Rasterizer()
    for family in ("Onest", "Oswald"):
        if not renderer.add_font(None, str(fonts / f"{family}.ttf").encode()):
            raise RuntimeError(f"Unable to register {family}")
    return renderer
