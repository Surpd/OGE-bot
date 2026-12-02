module.exports = element => {
  const outer = element.getBoundingClientRect();
  return {
    box: { x: outer.x, y: outer.y, width: outer.width, height: outer.height },
    failedAssets: [...document.images].some(image => !image.naturalWidth) ||
      [...document.fonts].some(font => font.status === "error") ||
      ![...document.fonts].some(font => font.status === "loaded"),
    overflow: element.scrollWidth > element.clientWidth + 1,
    clippedArt: [...element.querySelectorAll(".bop img, .bop blockquote")].some(child => {
      const r = child.getBoundingClientRect();
      return r.x < outer.x + 8 || r.y < outer.y + 8 ||
        r.right > outer.right - 8 || r.bottom > outer.bottom - 8;
    }),
    controls: element.querySelectorAll("button, a, input").length,
  };
};
