import assert from "node:assert/strict";
import test from "node:test";

import { flatten, HALF_MM, stretch } from "../app/static/js/board-photo.mjs";

/* A camera looking straight at the board: `mm` board millimetres per camera pixel, the board
   centre in the middle of a size x size picture, rows downwards. */
function straight(size, mm) {
  const half = size / 2;
  return { to_board: [[mm, 0, -half * mm], [0, -mm, half * mm], [0, 0, 1]], lens_k: 0, width: size, height: size };
}

function picture(size, colour) {
  const data = new Uint8ClampedArray(size * size * 4);
  for (let v = 0; v < size; v += 1) {
    for (let u = 0; u < size; u += 1) data.set([...colour(u, v), 255], (v * size + u) * 4);
  }
  return { width: size, height: size, data };
}

test("a flattened picture puts each board point where the camera sees it", () => {
  // The left half of the picture red, the right half blue; the board's 20 up.
  const view = straight(400, 1.2);
  const out = flatten(picture(400, u => (u < 200 ? [255, 0, 0] : [0, 0, 255])), view, 200);
  const at = (column, row) => Array.from(out.slice((row * 200 + column) * 4, (row * 200 + column) * 4 + 4));
  assert.deepEqual(at(80, 100), [255, 0, 0, 255]);
  assert.deepEqual(at(120, 100), [0, 0, 255, 255]);
  // 235 mm is past the picture's 240 mm half-width only near the corners' outside.
  assert.equal(HALF_MM, 235);
});

test("where the camera sees many pixels per output pixel they are averaged, not picked", () => {
  // A one-pixel checkerboard, about 2.6 camera pixels per output pixel (the cameras of the
  // reference board give 0.7 to 2): picking one pixel gives black and white speckle.
  const view = straight(800, 0.6);
  const out = flatten(picture(800, (u, v) => ((u + v) % 2 ? [255, 255, 255] : [0, 0, 0])), view, 300);
  const greys = [];
  for (let i = 0; i < out.length; i += 4) if (out[i + 3]) greys.push(out[i]);
  assert.ok(greys.length > 50000);
  const spread = Math.max(...greys) - Math.min(...greys);
  assert.ok(spread < 40, `grey levels spread over ${spread}`);
});

test("points the camera does not see stay transparent", () => {
  const view = straight(100, 1.0); // Sees only ±50 mm.
  const out = flatten(picture(100, () => [10, 20, 30]), view, 100);
  assert.equal(out[3], 0, "the corner of the 470 mm square is outside the picture");
  const centre = (50 * 100 + 50) * 4;
  assert.equal(out[centre + 3], 255);
});

test("a flat, greyish picture is stretched to black and white, keeping its hues", () => {
  // Grey from 60 to 170 with a reddish pixel; one transparent pixel is left alone.
  const data = new Uint8ClampedArray(4 * 102);
  for (let i = 0; i < 100; i += 1) data.set([60 + (110 * i) / 99, 60 + (110 * i) / 99, 60 + (110 * i) / 99, 255], i * 4);
  data.set([150, 100, 100, 255], 400);
  data.set([1, 2, 3, 0], 404);
  stretch(data);
  assert.ok(data[0] <= 5 && data[99 * 4] >= 250, `${data[0]}..${data[99 * 4]}`);
  assert.ok(data[400] > data[401] + 60, "red stays redder than green, more than before");
  assert.deepEqual(Array.from(data.slice(404, 408)), [1, 2, 3, 0]);
});

test("contrast is raised at most 2.5 times, so a nearly uniform picture keeps its noise low", () => {
  const data = new Uint8ClampedArray(4 * 100);
  for (let i = 0; i < 100; i += 1) data.set([118 + (i % 5), 118 + (i % 5), 118 + (i % 5), 255], i * 4);
  stretch(data);
  const greys = Array.from({ length: 100 }, (_, i) => data[i * 4]);
  assert.ok(Math.max(...greys) - Math.min(...greys) <= 11, `${Math.min(...greys)}..${Math.max(...greys)}`);
  assert.ok(Math.abs(greys.reduce((a, b) => a + b) / 100 - 127.5) < 3, "centred on middle grey");
});
