/* A loupe of the cameras' own pictures, for putting a dart right exactly where it is.

   Through each camera's calibration every board point has a pixel in that camera's picture,
   so for the board point under the pointer each camera shows its picture around that pixel,
   as it is (not flattened onto the board, which smears the dart), with a cross on the point.
   A dart's tip touches the board, so it is under the cross in every camera at once. The
   mouse wheel zooms the loupes in and out. */

const SIZE_PX = 170; // One loupe's side, in CSS pixels.
const SPANS = [40, 60, 90, 130, 190]; // Camera pixels across one loupe, from closest.
const CROSS = "#ff2bd6"; // Pink: the board itself is red, green, black and white.

export function invert3([[a, b, c], [d, e, f], [g, h, i]]) {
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
export function distort(view, u, v) {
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
    return { ...camera, toImage, bitmap, centreW: toImage[2][2] };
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

  let span = 1;
  let last = null;

  /* The pixel a board point (mm, y towards the 20) has in a camera's picture, or null. */
  function pixelOf(view, x, y) {
    const m = view.toImage, w = m[2][0] * x + m[2][1] * y + m[2][2];
    if (w * view.centreW <= 0) return null;
    return distort(view, (m[0][0] * x + m[0][1] * y + m[0][2]) / w, (m[1][0] * x + m[1][1] * y + m[1][2]) / w);
  }

  function paint({ view, canvas, context }, x, y) {
    const size = canvas.width, source = SPANS[span];
    context.fillStyle = "#18181b";
    context.fillRect(0, 0, size, size);
    const pixel = pixelOf(view, x, y);
    if (!pixel) return;
    context.imageSmoothingEnabled = true;
    context.imageSmoothingQuality = "high";
    context.drawImage(view.bitmap, pixel[0] - source / 2, pixel[1] - source / 2, source, source, 0, 0, size, size);
    // The cross, pink with a dark edge, open in the middle so the tip stays visible.
    const middle = size / 2, gap = size * 0.05, arm = size * 0.2;
    context.lineCap = "round";
    for (const [colour, width] of [["rgb(0 0 0 / .85)", 6 * scale], [CROSS, 3 * scale]]) {
      context.strokeStyle = colour;
      context.lineWidth = width;
      context.beginPath();
      for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
        context.moveTo(middle + dx * gap, middle + dy * gap);
        context.lineTo(middle + dx * arm, middle + dy * arm);
      }
      context.stroke();
    }
  }

  return {
    /** Shows the board point (mm, y towards the 20) beside the pointer at clientX/Y. */
    show(x, y, clientX, clientY) {
      last = [x, y, clientX, clientY];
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
    /** Closer (negative) or wider (positive); repaints where the loupe last was. */
    zoom(direction) {
      span = Math.max(0, Math.min(SPANS.length - 1, span + Math.sign(direction)));
      if (last && !element.hidden) this.show(...last);
    },
    remove() {
      element.remove();
    },
  };
}
