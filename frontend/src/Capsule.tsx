import { useEffect, useRef } from 'react';

// Deterministic stipple illustration. Project points on two rounded shells onto the canvas.
function paint(el: HTMLCanvasElement) {
  const c = el.getContext('2d')!;
  let seed = 71;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const tau = Math.PI * 2;
  el.width = 1440;
  el.height = 1000;
  c.scale(2, 2);
  c.translate(365, 246);
  function dot(x: number, y: number, r: number, fill: string, alpha = 1) {
    c.globalAlpha = alpha;
    c.fillStyle = fill;
    c.beginPath();
    c.arc(x, y, r, 0, tau);
    c.fill();
  }
  const ink = '#004e49',
    sea = '#007866',
    mint = '#75d0b5';
  c.strokeStyle = '#448e81';
  c.lineWidth = 0.7;
  for (let j = 0; j < 3; j++) {
    c.globalAlpha = j === 0 ? 0.42 : 0.27;
    c.setLineDash(j === 0 ? [] : [2, 5]);
    c.beginPath();
    c.ellipse(0, 0, 318 - j * 36, 113 + j * 31, j === 2 ? -0.72 : 0.24, 0, tau);
    c.stroke();
  }
  for (const [x, y] of [
    [-266, -117],
    [247, 144],
    [73, -203],
    [-138, 177],
    [-305, 24],
    [274, -121],
  ]) {
    dot(x, y, 5, '#f8faf5');
    dot(x, y, 3.3, sea);
  }
  c.rotate(-0.62);
  function position(x: number, y: number, z: number) {
    return [x * 0.965 + z * 0.26, y];
  }
  for (let i = 0; i < 2200; i++) {
    const t = random() * 2 - 1;
    const [x, y] = position(t * 360, Math.sin(t * 8) * 40 + (random() - 0.5) * 250, 0);
    dot(x, y, random() * 1.25, sea, 0.04 + random() * 0.21);
  }
  // Soft contact shadow under the suspended halves
  function shell(side: number) {
    const R = 91,
      L = 108,
      gap = 53,
      off = side * gap * 0.965;
    c.save();
    c.translate(off, 0);
    c.scale(side, 1);
    const path = new Path2D();
    path.moveTo(0, -R);
    path.lineTo(L, -R);
    path.arc(L, 0, R, -Math.PI / 2, Math.PI / 2);
    path.lineTo(0, R);
    path.ellipse(0, 0, 24, R, 0, Math.PI / 2, Math.PI * 1.5);
    path.closePath();
    const gradient = c.createLinearGradient(0, -R, 0, R);
    const colors =
      side > 0
        ? ['#0b776b', '#51b29d', '#148675', '#00645d', '#003c39', '#096e60']
        : ['#8bc9b7', '#ecfff7', '#bae9d9', '#95d8c1', '#50a895', '#a2ddcc'];
    colors.forEach((color, i) => gradient.addColorStop([0, 0.15, 0.39, 0.7, 0.91, 1][i], color));
    c.globalAlpha = side > 0 ? 0.96 : 0.77;
    c.fillStyle = gradient;
    c.fill(path);
    c.restore();
    for (let i = 0; i < 33500; i++) {
      const a = random() * Math.PI,
        u = random() * 2;
      const z = u < 1 ? 1 : Math.sqrt(1 - (u - 1) ** 2);
      const [x, y] = position(
        side * (gap + Math.min(u, 1) * L + Math.max(0, u - 1) * R),
        Math.cos(a) * R * z,
        Math.sin(a) * R * z,
      );
      const bright = random() > 0.68;
      dot(x, y, 0.12 + random() * 0.93, bright ? '#dbfff0' : ink, (bright ? 0.6 : 0.47) * random());
    }
    c.globalAlpha = 1;
    c.setLineDash([]);
    c.beginPath();
    c.ellipse(off, 0, 24, R, 0, 0, tau);
    c.fillStyle = side > 0 ? '#014a43' : '#b8ecda';
    c.fill();
    c.strokeStyle = side > 0 ? '#68bfa9' : '#418e80';
    c.lineWidth = 1.7;
    c.stroke();
    for (let i = 0; i < 2300; i++) {
      const a = random() * tau,
        r = Math.sqrt(random());
      dot(
        off + Math.sin(a) * r * 24,
        Math.cos(a) * r * R,
        random(),
        side > 0 ? mint : ink,
        random() * 0.52,
      );
    }
  }
  shell(1);
  for (let i = 0; i < 1650; i++) {
    const t = random() - 0.5;
    const x = t * 109,
      y = (random() - 0.5) * (163 - Math.abs(t) * 70);
    const r = random() ** 3 * 3 + 0.4;
    dot(
      x,
      y,
      r,
      [ink, sea, mint, '#d69b50', '#f2ffef'][Math.floor(random() * 5)],
      0.55 + random() * 0.45,
    );
  }
  shell(-1);
  for (let i = 0; i < 370; i++) {
    const y = (random() > 0.5 ? 1 : -1) * (50 + random() * 160);
    const x = Math.sin(y * 0.026) * 50 + (random() - 0.5) * 115;
    dot(x, y, random() ** 3 * 2.9 + 0.35, i % 7 === 0 ? '#d69b50' : sea, 1 - Math.abs(y) / 235);
  }
}
export function Capsule() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    if (ref.current) paint(ref.current);
  }, []);
  return <canvas ref={ref} className="capsule" aria-hidden="true" />;
}
