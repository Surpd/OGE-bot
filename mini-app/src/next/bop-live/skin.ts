// Sample one continuous skin. Adjacent cells share vertices, including at the
// collar and cuffs. Interpolate premultiplied colours at transparent edges.
export function skin(canvas: HTMLCanvasElement, source: HTMLImageElement) {
  const w = canvas.width = source.naturalWidth;
  const h = canvas.height = source.naturalHeight;
  const g = canvas.getContext("2d")!;
  g.drawImage(source, 0, 0);
  const texture = g.getImageData(0, 0, w, h);
  const pixels = texture.data;
  const frame = g.createImageData(w, h);
  const out = frame.data;
  const stride = 4 * w;

  const step = 5;
  const cols = Math.ceil(w / step) + 1;
  const rows = Math.ceil(h / step) + 1;
  const nodes = Array.from({ length: cols * rows }, (_, i) => ({
    x: (i % cols) * step, y: Math.floor(i / cols) * step, u: 0, v: 0,
  }));

  function draw(place: (point: typeof nodes[number]) => void) {
    for (const point of nodes) place(point);
    for (let y = 0; y < h; y++) {
      const row = Math.floor(y / step) * cols;
      const t = (y % step) / step;
      let index = y * stride;
      for (let col = 0; col < cols - 1; col++) {
        const a = nodes[row + col], b = nodes[row + col + 1];
        const c = nodes[row + cols + col], d = nodes[row + cols + col + 1];
        let u = a.u + t * (c.u - a.u), v = a.v + t * (c.v - a.v);
        const du = (b.u + t * (d.u - b.u) - u) / step;
        const dv = (b.v + t * (d.v - b.v) - v) / step;
        const count = Math.min(step, w - col * step);
        for (let k = 0; k < count; k++, index += 4, u += du, v += dv) {
          if (u < 0 || u >= w - 1 || v < 0 || v >= h - 1) {
            out[index + 3] = 0;
            continue;
          }
          const x0 = Math.floor(u), y0 = Math.floor(v);
          const f = u - x0, l = v - y0;
          const i = y0 * stride + 4 * x0, j = i + stride;
          const tl = (1 - f) * (1 - l) * pixels[i + 3];
          const tr = f * (1 - l) * pixels[i + 7];
          const bl = (1 - f) * l * pixels[j + 3];
          const br = f * l * pixels[j + 7];
          const alpha = tl + tr + bl + br;
          out[index + 3] = alpha;
          if (!alpha) continue;
          for (let ch = 0; ch < 3; ch++) {
            out[index + ch] = (tl * pixels[i + ch] + tr * pixels[i + 4 + ch] +
              bl * pixels[j + ch] + br * pixels[j + 4 + ch]) / alpha;
          }
        }
      }
    }
    g.putImageData(frame, 0, 0);
  }
  return { draw, pixels, w, h };
}
