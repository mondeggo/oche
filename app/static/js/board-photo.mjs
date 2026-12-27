/* A camera's picture flattened onto the board, face-on with the 20 up, as OcheCore's live
   board shows it: Play can show it instead of the drawn board.

   Through a camera's calibration every board point has a pixel in its picture. The mapping
   is computed exactly every few output pixels and interpolated between (it is smooth);
   colours are read between pixels, and where the camera sees the board at a slant, so that
   several of its pixels fall in one output pixel, up to 4x4 points are averaged. Picking
   one pixel per output pixel there made the picture shimmer with noise and look jagged. */
import { distort, invert3 } from "./camera-loupe.mjs";

export const HALF_MM = 235; // The flattened picture covers -235..235 mm.
const STRETCH_MAX = 2.5; // The most contrast is raised, so noise is not raised with it.
const GRID = 8; // Output pixels between exactly mapped points.

/** The camera pixel seen at board point (x, y) mm, y towards the 20; null behind the camera. */
function pixelAt(view, toImage, x, y) {
  const w = toImage[2][0] * x + toImage[2][1] * y + toImage[2][2];
  // A homography's sign is arbitrary: points in front of the camera share the centre's sign.
  if (w * toImage[2][2] <= 0) return null;
  return distort(view,
    (toImage[0][0] * x + toImage[0][1] * y + toImage[0][2]) / w,
    (toImage[1][0] * x + toImage[1][1] * y + toImage[1][2]) / w);
}

/** Flattens picture {width, height, data: RGBA} with a camera's calibration view into a
    size x size RGBA array (transparent where the camera does not see); null if it cannot. */
export function flatten(picture, view, size) {
  const toImage = invert3(view.to_board);
  if (!toImage) return null;
  const { width, height, data: pixels } = picture;
  const out = new Uint8ClampedArray(size * size * 4);
  const mmPerPx = (2 * HALF_MM) / size;
  const cells = Math.ceil(size / GRID);
  const grid = [];
  for (let gy = 0; gy <= cells; gy += 1) {
    for (let gx = 0; gx <= cells; gx += 1) {
      grid.push(pixelAt(view, toImage, gx * GRID * mmPerPx - HALF_MM, HALF_MM - gy * GRID * mmPerPx));
    }
  }
  const corner = (gx, gy) => grid[gy * (cells + 1) + gx];
  const sum = [0, 0, 0];
  const add = (u, v) => {
    if (!(u >= 0 && v >= 0 && u <= width - 1 && v <= height - 1)) return false;
    const u0 = Math.min(Math.floor(u), width - 2), v0 = Math.min(Math.floor(v), height - 2);
    const fu = u - u0, fv = v - v0;
    const i00 = (v0 * width + u0) * 4, i10 = i00 + 4, i01 = i00 + width * 4, i11 = i01 + 4;
    const w00 = (1 - fu) * (1 - fv), w10 = fu * (1 - fv), w01 = (1 - fu) * fv, w11 = fu * fv;
    for (let c = 0; c < 3; c += 1) {
      sum[c] += pixels[i00 + c] * w00 + pixels[i10 + c] * w10 + pixels[i01 + c] * w01 + pixels[i11 + c] * w11;
    }
    return true;
  };
  for (let gy = 0; gy < cells; gy += 1) {
    for (let gx = 0; gx < cells; gx += 1) {
      const a = corner(gx, gy), b = corner(gx + 1, gy), c = corner(gx, gy + 1), d = corner(gx + 1, gy + 1);
      if (!a || !b || !c || !d) continue;
      // Camera pixels per output pixel across this cell, along each axis.
      const across = Math.max(Math.hypot(b[0] - a[0], b[1] - a[1]), Math.hypot(d[0] - c[0], d[1] - c[1])) / GRID;
      const down = Math.max(Math.hypot(c[0] - a[0], c[1] - a[1]), Math.hypot(d[0] - b[0], d[1] - b[1])) / GRID;
      const nx = Math.min(4, Math.max(1, Math.ceil(across)));
      const ny = Math.min(4, Math.max(1, Math.ceil(down)));
      for (let row = gy * GRID; row < Math.min((gy + 1) * GRID, size); row += 1) {
        for (let column = gx * GRID; column < Math.min((gx + 1) * GRID, size); column += 1) {
          sum[0] = sum[1] = sum[2] = 0;
          let count = 0;
          for (let sy = 0; sy < ny; sy += 1) {
            const ty = (row - gy * GRID + (sy + 0.5) / ny) / GRID;
            for (let sx = 0; sx < nx; sx += 1) {
              const tx = (column - gx * GRID + (sx + 0.5) / nx) / GRID;
              const u = (a[0] * (1 - tx) + b[0] * tx) * (1 - ty) + (c[0] * (1 - tx) + d[0] * tx) * ty;
              const v = (a[1] * (1 - tx) + b[1] * tx) * (1 - ty) + (c[1] * (1 - tx) + d[1] * tx) * ty;
              if (add(u, v)) count += 1;
            }
          }
          if (!count) continue;
          const to = (row * size + column) * 4;
          out[to] = sum[0] / count;
          out[to + 1] = sum[1] / count;
          out[to + 2] = sum[2] / count;
          out[to + 3] = 255;
        }
      }
    }
  }
  return out;
}

/** Raises the contrast of RGBA pixels in place: the darkest and brightest 1 % of the visible
    pixels' brightness go to black and white, all channels by the same factor so the colours
    keep their hue, at most STRETCH_MAX times. Dim cameras give a flat, greyish board. */
export function stretch(data) {
  const counts = new Uint32Array(256);
  let total = 0;
  for (let i = 0; i < data.length; i += 4) {
    if (!data[i + 3]) continue;
    counts[Math.round(0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2])] += 1;
    total += 1;
  }
  if (!total) return data;
  const level = share => {
    let seen = 0;
    for (let value = 0; value < 256; value += 1) {
      seen += counts[value];
      if (seen >= share * total) return value;
    }
    return 255;
  };
  let low = level(0.01), high = level(0.99);
  if (high - low < 1) return data;
  const gain = Math.min(STRETCH_MAX, 255 / (high - low));
  // A capped stretch stays centred on the picture's middle grey.
  const middle = (low + high) / 2;
  low = middle - 127.5 / gain;
  for (let i = 0; i < data.length; i += 4) {
    if (!data[i + 3]) continue;
    for (let c = 0; c < 3; c += 1) data[i + c] = (data[i + c] - low) * gain;
  }
  return data;
}

/** A camera's latest picture flattened, as an object URL of a PNG; null if it cannot be. */
export async function flattenedPicture(view, pictureUrl, size = 720) {
  const response = await fetch(pictureUrl, { cache: "no-store" });
  if (!response.ok) return null;
  const bitmap = await createImageBitmap(await response.blob());
  const source = new OffscreenCanvas(bitmap.width, bitmap.height);
  const context = source.getContext("2d");
  context.drawImage(bitmap, 0, 0);
  const picture = context.getImageData(0, 0, bitmap.width, bitmap.height);
  const data = flatten(picture, view, size);
  if (!data) return null;
  stretch(data);
  const output = new OffscreenCanvas(size, size);
  output.getContext("2d").putImageData(new ImageData(data, size, size), 0, 0);
  return URL.createObjectURL(await output.convertToBlob({ type: "image/png" }));
}
