import React, { useEffect, useRef } from 'react';

const GLYPHS = ['·', '·', '·', '+', '~', ':'];

/**
 * Reusable interactive #FFF4DE ASCII & dot acoustic wave canvas from Stitch design system.
 * Mounted once at App level behind all 4 screens, respecting prefers-reduced-motion.
 */
export default function AmbientAcousticCanvas() {
  const canvasRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    const ctx = canvas.getContext('2d');
    if (!ctx) return undefined;

    let width = 0;
    let height = 0;
    let mouseX = -9999;
    let mouseY = -9999;
    let time = 0;
    let rafId = null;
    const prefersReduced =
      window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = window.innerWidth;
      height = window.innerHeight;
      canvas.width = Math.max(1, Math.floor(width * dpr));
      canvas.height = Math.max(1, Math.floor(height * dpr));
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    const drawPattern = () => {
      ctx.clearRect(0, 0, width, height);
      const spacing = 36;
      const cols = Math.ceil(width / spacing) + 1;
      const rows = Math.ceil(height / spacing) + 1;

      ctx.font = '13px monospace';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';

      for (let r = 0; r < rows; r++) {
        for (let c = 0; c < cols; c++) {
          const bx = c * spacing;
          const by = r * spacing;

          const wave = Math.sin(c * 0.25 + time * 1.1) * Math.cos(r * 0.22 - time * 0.7);
          let dx = 0;
          let dy = wave * 4;
          let boost = 0;

          const distX = bx - mouseX;
          const distY = by - mouseY;
          const dist = Math.sqrt(distX * distX + distY * distY);
          if (dist < 150 && dist > 0.1) {
            const force = 1 - dist / 150;
            dx += (distX / dist) * force * 14;
            dy += (distY / dist) * force * 14;
            boost = force * 0.35;
          }

          const alpha = Math.max(0.12, Math.min(0.58, 0.22 + (wave + 1) * 0.11 + boost));
          ctx.fillStyle = `rgba(255, 244, 222, ${alpha.toFixed(3)})`;

          const idx = Math.abs(Math.floor((c + r + (wave > 0.35 ? 3 : 0)) % GLYPHS.length));
          if (wave > 0.48 || boost > 0.12) {
            ctx.fillText(GLYPHS[idx], bx + dx, by + dy);
          } else {
            ctx.beginPath();
            ctx.arc(bx + dx, by + dy, 1.45, 0, Math.PI * 2);
            ctx.fill();
          }
        }
      }
    };

    const tick = () => {
      time += 0.018;
      drawPattern();
      if (!prefersReduced) {
        rafId = requestAnimationFrame(tick);
      }
    };

    const handleMove = (e) => {
      mouseX = e.clientX;
      mouseY = e.clientY;
    };
    const handleLeave = () => {
      mouseX = -9999;
      mouseY = -9999;
    };
    const handleResize = () => {
      resize();
      if (prefersReduced) drawPattern();
    };

    window.addEventListener('pointermove', handleMove, { passive: true });
    window.addEventListener('pointerleave', handleLeave);
    window.addEventListener('resize', handleResize);

    resize();
    tick();

    return () => {
      if (rafId) cancelAnimationFrame(rafId);
      window.removeEventListener('pointermove', handleMove);
      window.removeEventListener('pointerleave', handleLeave);
      window.removeEventListener('resize', handleResize);
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      className="no-print fixed inset-0 w-full h-full pointer-events-none z-0"
      aria-hidden="true"
    />
  );
}
