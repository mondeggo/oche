/* A loupe of the cameras' own pictures, for putting a dart right exactly where it is.

   Through each camera's calibration every board point has a pixel in that camera's picture,
   so for the board point under the pointer each camera shows the same few millimetres of the
   board, face-on, with a cross at the point. A dart's tip touches the board, so it sits under
   the cross in every camera at once; its barrel and flight lean away from it, differently in
   each view. */

const SPAN_MM = 24; // The board shown across one loupe.
const SIZE_PX = 150; // One loupe's side, in CSS pixels.

function invert3([[a, b, c], [d, e, f], [g, h, i]]) {
  const A = e * i - f * h, B = -(d * i - f * g), C = d * h - e * g;
  const det = a * A + b * B + c * C;
  if (!Number.isFinite(det) || Math.abs(det) < 1e-12) return null;
  return [
    [A / det, -(b * i - c * h) / det, (b * f - c * e) / det],
    [B / det, (a * i - c * g) / det, -(a * f - c * d) / det],
    [C / det, -(a * h - b * g) / det, (a * e - b * d) / det],
  ];
}

/* Where the lens shows a distortion-free pixel, as OcheCore's `Lens::distort`: undistorting
   scales a pixel's offset from the image centre by 1 + k·r², r over the image width. */
function distort(view, u, v) {
  const k = view.lens_k || 0;
  const cx = (view.width - 1) / 2, cy = (view.height - 1) / 2;
  const dx = u - cx, dy = v - cy, target = Math.hypot(dx, dy);
  if (!k || !target) return [u, v];
  const a = k / (view.width * view.width);
  let r = target;
  for (let i = 0; i < 20; i += 1) {
    const slope = 1 + 3 * a * r * r;
    if (slope <= 0) return null;
    const step = (r * (1 + a * r * r) - target) / slope;
    r -= step;
    if (Math.abs(step) < 1e-9) break;
  }
  return r > 0 ? [cx + (dx * r) / target, cy + (dy * r) / target] : null;
}

/** The calibrated cameras with their pictures, ready to sample; [] when there are none. */
export async function loadCameraViews(listUrl, pictureUrl) {
  const response = await fetch(listUrl, { cache: "no-store" });
  if (!response.ok) return [];
  const { cameras } = await response.json();
  const views = await Promise.all((cameras || []).map(async camera => {
    const toImage = invert3(camera.to_board);
    const picture = await fetch(pictureUrl(camera.slot), { cache: "no-store" });
    if (!toImage || !picture.ok) return null;
    const bitmap = await createImageBitmap(await picture.blob());
    const canvas = new OffscreenCanvas(bitmap.width, bitmap.height);
    const context = canvas.getContext("2d");
    context.drawImage(bitmap, 0, 0);
    return { ...camera, toImage, pixels: context.getImageData(0, 0, bitmap.width, bitmap.height),
      centreW: toImage[2][2] };
  }));
  return views.filter(Boolean);
}

/** A floating row of loupes, one per camera, shown beside the pointer. */
export function createLoupe(views, caption) {
  const element = document.createElement("div");
  element.className = "camera-loupe";
  element.hidden = true;
  element.setAttribute("aria-hidden", "true");
  const scale = window.devicePixelRatio || 1;
  const panes = views.map(view => {
    const figure = document.createElement("figure");
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = Math.round(SIZE_PX * scale);
    canvas.style.width = canvas.style.height = `${SIZE_PX}px`;
    const label = document.createElement("figcaption");
    label.textContent = caption(view.slot);
    figure.append(canvas, label);
    element.append(figure);
    return { view, canvas, context: canvas.getContext("2d") };
  });
  document.body.append(element);

  function paint({ view, canvas, context }, x, y) {
    const size = canvas.width, image = context.createImageData(size, size);
    const { toImage: m, pixels, centreW } = view;
    const mmPerPx = SPAN_MM / size;
    for (let row = 0; row < size; row += 1) {
      // Board y points to the 20; rows point down.
      const by = y + SPAN_MM / 2 - (row + 0.5) * mmPerPx;
      for (let column = 0; column < size; column += 1) {
        const bx = x - SPAN_MM / 2 + (column + 0.5) * mmPerPx;
        const w = m[2][0] * bx + m[2][1] * by + m[2][2];
        if (w * centreW <= 0) continue;
        const pixel = distort(view, (m[0][0] * bx + m[0][1] * by + m[0][2]) / w, (m[1][0] * bx + m[1][1] * by + m[1][2]) / w);
        if (!pixel) continue;
        const u = Math.round(pixel[0]), v = Math.round(pixel[1]);
        if (u < 0 || v < 0 || u >= pixels.width || v >= pixels.height) continue;
        const from = (v * pixels.width + u) * 4, to = (row * size + column) * 4;
        image.data[to] = pixels.data[from];
        image.data[to + 1] = pixels.data[from + 1];
        image.data[to + 2] = pixels.data[from + 2];
        image.data[to + 3] = 255;
      }
    }
    context.putImageData(image, 0, 0);
    // The cross: where the dart's tip goes.
    context.strokeStyle = "#ff2d55";
    context.lineWidth = Math.max(1, scale);
    const middle = size / 2, gap = size * 0.06, arm = size * 0.22;
    context.beginPath();
    for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
      context.moveTo(middle + dx * gap, middle + dy * gap);
      context.lineTo(middle + dx * arm, middle + dy * arm);
    }
    context.stroke();
  }

  return {
    /** Shows the board point (mm, y towards the 20) beside the pointer at clientX/Y. */
    show(x, y, clientX, clientY) {
      for (const pane of panes) paint(pane, x, y);
      element.hidden = false;
      const width = element.offsetWidth, height = element.offsetHeight;
      const left = clientX + 24 + width > innerWidth ? clientX - 24 - width : clientX + 24;
      const top = Math.min(Math.max(8, clientY - height / 2), innerHeight - height - 8);
      element.style.left = `${Math.max(8, left)}px`;
      element.style.top = `${top}px`;
    },
    hide() {
      element.hidden = true;
    },
    remove() {
      element.remove();
    },
  };
}
