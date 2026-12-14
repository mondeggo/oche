/* Draws a link as a QR code with the bundled generator (/static/vendor/qrcode/qrcode.js). */
export function drawQr(element, url) {
  if (element.dataset.url === url) return;
  element.dataset.url = url;
  const code = window.qrcode(0, "M");
  code.addData(url);
  code.make();
  // Black on white with a quiet zone, so phones read it in a dark room too.
  element.innerHTML = code.createSvgTag({ cellSize: 4, margin: 8, scalable: true });
}
