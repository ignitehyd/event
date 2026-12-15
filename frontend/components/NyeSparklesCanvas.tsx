"use client";

import { useEffect, useRef } from "react";

interface RgbColor {
  r: number;
  g: number;
  b: number;
}

interface FloatingStar {
  x: number;
  y: number;
  vx: number;
  vy: number;
  radius: number;
  sprite: HTMLCanvasElement;
  color: RgbColor;
  baseAlpha: number;
  twinklePhase: number;
  twinkleSpeed: number;
  fadePhase: number;
  fadeSpeed: number;
}

interface BrightSparkle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  maxRadius: number;
  life: number;
  maxLife: number;
  color: RgbColor;
  rotation: number;
}

interface CornerParticle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  gravity: number;
  drag: number;
  size: number;
  alpha: number;
  life: number;
  maxLife: number;
  color: RgbColor;
  sprite: HTMLCanvasElement;
  twinklePhase: number;
  twinkleSpeed: number;
  trail: Array<{ x: number; y: number }>;
}

interface CornerSparkle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  size: number;
  life: number;
  maxLife: number;
  color: RgbColor;
  isStar: boolean;
}

const PALETTE: RgbColor[] = [
  { r: 255, g: 215, b: 90 },   // Golden
  { r: 255, g: 232, b: 133 },  // Warm yellow
  { r: 255, g: 168, b: 38 },   // Amber
  { r: 255, g: 127, b: 0 },    // Deep orange-gold
  { r: 255, g: 249, b: 235 },  // Soft white
];

export function NyeSparklesCanvas() {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const prefersReducedMotion =
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

    let width = 0;
    let height = 0;
    let dpr = 1;
    let animId = 0;
    let stars: FloatingStar[] = [];
    let brightSparkles: BrightSparkle[] = [];
    let cornerParticles: CornerParticle[] = [];
    let cornerSparkles: CornerSparkle[] = [];

    const sprites = PALETTE.map((c) => {
      const off = document.createElement("canvas");
      off.width = 24;
      off.height = 24;
      const octx = off.getContext("2d");
      if (octx) {
        const grad = octx.createRadialGradient(12, 12, 0, 12, 12, 12);
        grad.addColorStop(0, "rgba(255, 255, 255, 1)");
        grad.addColorStop(0.22, `rgba(${c.r},${c.g},${c.b}, 0.9)`);
        grad.addColorStop(0.55, `rgba(${c.r},${c.g},${c.b}, 0.25)`);
        grad.addColorStop(1, `rgba(${c.r},${c.g},${c.b}, 0)`);
        octx.fillStyle = grad;
        octx.fillRect(0, 0, 24, 24);
      }
      return off;
    });

    const createStar = (randomY: boolean): FloatingStar => {
      const colorIndex = Math.floor(Math.random() * PALETTE.length);
      const sizeRoll = Math.random();
      const radius =
        sizeRoll < 0.72
          ? 1.8 + Math.random() * 2.2
          : sizeRoll < 0.94
            ? 3.5 + Math.random() * 2.5
            : 5.5 + Math.random() * 3.0;
      return {
        x: Math.random() * width,
        y: randomY ? Math.random() * height : height + Math.random() * 20,
        vx: (Math.random() - 0.5) * 0.14,
        vy: -0.06 - Math.random() * 0.22,
        radius,
        sprite: sprites[colorIndex],
        color: PALETTE[colorIndex],
        baseAlpha: 0.22 + Math.random() * 0.68,
        twinklePhase: Math.random() * Math.PI * 2,
        twinkleSpeed: 0.015 + Math.random() * 0.045,
        fadePhase: Math.random() * Math.PI * 2,
        fadeSpeed: 0.004 + Math.random() * 0.012,
      };
    };

    const spawnBrightSparkle = () => {
      const colorIndex = Math.floor(Math.random() * PALETTE.length);
      brightSparkles.push({
        x: Math.random() * width,
        y: Math.random() * height,
        vx: (Math.random() - 0.5) * 0.12,
        vy: -0.08 - Math.random() * 0.16,
        maxRadius: 6 + Math.random() * 9,
        life: 0,
        maxLife: 70 + Math.random() * 70,
        color: PALETTE[colorIndex],
        rotation: Math.random() * Math.PI * 0.25,
      });
    };

    const spawnCornerParticle = (corner: "left" | "right") => {
      const diag = Math.hypot(width, height);
      const speedScale = Math.max(0.55, Math.min(1.25, diag / 1450));
      const startX =
        corner === "left" ? width * (0.01 + Math.random() * 0.04) : width * (0.95 + Math.random() * 0.04);
      const startY = height * (0.97 + Math.random() * 0.03);
      const baseAngle = corner === "left" ? -Math.PI * 0.3 : -Math.PI * 0.7;
      const spread = (Math.random() - 0.5) * 0.44;
      const angle = baseAngle + spread;
      const speed = (4.2 + Math.random() * 4.8) * speedScale;
      const colorIdx = Math.floor(Math.random() * 4);
      const color = PALETTE[colorIdx];

      cornerParticles.push({
        x: startX,
        y: startY,
        vx: Math.cos(angle) * speed,
        vy: Math.sin(angle) * speed,
        gravity: (0.022 + Math.random() * 0.014) * speedScale,
        drag: 0.992,
        size: (width < 640 ? 1.4 : 1.7) + Math.random() * 1.8,
        alpha: 0.85 + Math.random() * 0.15,
        life: 0,
        maxLife: 95 + Math.random() * 75,
        color,
        sprite: sprites[colorIdx],
        twinklePhase: Math.random() * Math.PI * 2,
        twinkleSpeed: 0.12 + Math.random() * 0.18,
        trail: [],
      });
    };

    const spawnCornerSparkle = (x: number, y: number, color: RgbColor) => {
      cornerSparkles.push({
        x: x + (Math.random() - 0.5) * 18,
        y: y + (Math.random() - 0.5) * 18,
        vx: (Math.random() - 0.5) * 0.8,
        vy: -0.3 - Math.random() * 0.9,
        size: 1.8 + Math.random() * 3.0,
        life: 0,
        maxLife: 24 + Math.random() * 24,
        color,
        isStar: Math.random() < 0.42,
      });
    };

    const initField = () => {
      const targetCount = width < 640 ? 900 : 1850;
      stars = Array.from({ length: targetCount }, () => createStar(true));
      brightSparkles = [];
      const initialBright = width < 640 ? 10 : 18;
      for (let b = 0; b < initialBright; b += 1) {
        brightSparkles.push({
          x: Math.random() * width,
          y: Math.random() * height,
          vx: (Math.random() - 0.5) * 0.12,
          vy: -0.08 - Math.random() * 0.16,
          maxRadius: 6 + Math.random() * 9,
          life: Math.floor(Math.random() * 80),
          maxLife: 80 + Math.random() * 60,
          color: PALETTE[Math.floor(Math.random() * PALETTE.length)],
          rotation: Math.random() * Math.PI * 0.25,
        });
      }
      cornerParticles = [];
      cornerSparkles = [];
      for (let w = 0; w < 38; w += 1) {
        spawnCornerParticle(w % 2 === 0 ? "left" : "right");
        for (let k = 0; k < cornerParticles.length; k += 1) {
          const pk = cornerParticles[k];
          pk.trail.push({ x: pk.x, y: pk.y });
          if (pk.trail.length > 10) pk.trail.shift();
          pk.x += pk.vx;
          pk.y += pk.vy;
          pk.vy += pk.gravity;
          pk.life += 1;
        }
      }
    };

    const resize = () => {
      const rect = canvas.parentElement
        ? canvas.parentElement.getBoundingClientRect()
        : { width: window.innerWidth, height: window.innerHeight };
      const nextW = Math.max(320, rect.width);
      const nextH = Math.max(480, rect.height);
      const needsInit = stars.length === 0 || Math.abs(nextW - width) > 80 || Math.abs(nextH - height) > 80;
      width = nextW;
      height = nextH;
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (needsInit) initField();
    };

    const drawFourPointSparkle = (
      x: number,
      y: number,
      radius: number,
      alpha: number,
      color: RgbColor,
      rotation: number
    ) => {
      ctx.save();
      ctx.translate(x, y);
      ctx.rotate(rotation);

      const glow = ctx.createRadialGradient(0, 0, 0, 0, 0, radius * 1.1);
      glow.addColorStop(0, `rgba(255, 255, 255, ${alpha})`);
      glow.addColorStop(0.3, `rgba(${color.r},${color.g},${color.b},${alpha * 0.65})`);
      glow.addColorStop(1, `rgba(${color.r},${color.g},${color.b}, 0)`);
      ctx.fillStyle = glow;
      ctx.beginPath();
      ctx.arc(0, 0, radius * 1.1, 0, Math.PI * 2);
      ctx.fill();

      ctx.fillStyle = `rgba(255, 252, 240, ${Math.min(1, alpha * 1.1)})`;
      ctx.beginPath();
      for (let i = 0; i < 4; i += 1) {
        const a = (i * Math.PI) / 2;
        const ox = Math.cos(a) * radius;
        const oy = Math.sin(a) * radius;
        const ix = Math.cos(a + Math.PI / 4) * (radius * 0.14);
        const iy = Math.sin(a + Math.PI / 4) * (radius * 0.14);
        if (i === 0) ctx.moveTo(ox, oy);
        else ctx.lineTo(ox, oy);
        ctx.lineTo(ix, iy);
      }
      ctx.closePath();
      ctx.fill();
      ctx.restore();
    };

    const step = () => {
      ctx.clearRect(0, 0, width, height);
      ctx.globalCompositeOperation = "lighter";

      for (let i = 0; i < stars.length; i += 1) {
        const st = stars[i];
        st.x += st.vx;
        st.y += st.vy;
        st.twinklePhase += st.twinkleSpeed;
        st.fadePhase += st.fadeSpeed;

        if (st.y < -12) {
          st.y = height + 12;
          st.x = Math.random() * width;
        }
        if (st.x < -12) st.x = width + 12;
        else if (st.x > width + 12) st.x = -12;

        const twinkle = 0.45 + 0.55 * (0.5 + 0.5 * Math.sin(st.twinklePhase));
        const slowFade = 0.25 + 0.75 * (0.5 + 0.5 * Math.sin(st.fadePhase));
        const alpha = st.baseAlpha * twinkle * slowFade;

        if (alpha > 0.03) {
          ctx.globalAlpha = alpha;
          const r = st.radius;
          ctx.drawImage(st.sprite, st.x - r, st.y - r, r * 2, r * 2);
        }
      }

      ctx.globalAlpha = 1;

      if (brightSparkles.length < (width < 640 ? 12 : 22) && Math.random() < 0.09) {
        spawnBrightSparkle();
      }

      for (let j = brightSparkles.length - 1; j >= 0; j -= 1) {
        const bs = brightSparkles[j];
        bs.x += bs.vx;
        bs.y += bs.vy;
        bs.life += 1;

        const prog = bs.life / bs.maxLife;
        const curve = Math.sin(prog * Math.PI);
        const curRadius = bs.maxRadius * (0.35 + 0.65 * curve);
        const curAlpha = curve * 0.92;

        if (bs.life >= bs.maxLife || curAlpha <= 0.01) {
          brightSparkles.splice(j, 1);
          continue;
        }

        drawFourPointSparkle(bs.x, bs.y, curRadius, curAlpha, bs.color, bs.rotation);
      }

      const spawnChance = width < 640 ? 0.55 : 0.82;
      if (Math.random() < spawnChance) spawnCornerParticle("left");
      if (Math.random() < spawnChance) spawnCornerParticle("right");

      for (let c = cornerParticles.length - 1; c >= 0; c -= 1) {
        const p = cornerParticles[c];
        p.trail.push({ x: p.x, y: p.y });
        if (p.trail.length > 13) p.trail.shift();

        p.vx *= p.drag;
        p.vy = p.vy * p.drag + p.gravity;
        p.x += p.vx;
        p.y += p.vy;
        p.life += 1;
        p.twinklePhase += p.twinkleSpeed;

        const progress = p.life / p.maxLife;
        const fadeLife = progress < 0.6 ? 1 : Math.max(0, 1 - (progress - 0.6) / 0.4);
        const fadeTop = p.y < height * 0.18 ? Math.max(0, p.y / (height * 0.18)) : 1;
        const pTwinkle = 0.72 + 0.28 * Math.sin(p.twinklePhase);
        const currentAlpha = p.alpha * fadeLife * fadeTop * pTwinkle;

        if (currentAlpha > 0.2 && Math.random() < 0.08) {
          spawnCornerSparkle(p.x, p.y, p.color);
        }

        if (p.life >= p.maxLife || currentAlpha <= 0.01 || p.y < -40) {
          cornerParticles.splice(c, 1);
          continue;
        }

        if (p.trail.length > 1) {
          for (let t = 1; t < p.trail.length; t += 1) {
            const prev = p.trail[t - 1];
            const curr = p.trail[t];
            const trailFactor = t / p.trail.length;
            ctx.beginPath();
            ctx.moveTo(prev.x, prev.y);
            ctx.lineTo(curr.x, curr.y);
            ctx.strokeStyle = `rgba(${p.color.r},${p.color.g},${p.color.b},${currentAlpha * trailFactor * 0.45})`;
            ctx.lineWidth = p.size * trailFactor * 1.15;
            ctx.lineCap = "round";
            ctx.stroke();
          }
        }

        ctx.globalAlpha = currentAlpha;
        const gr = p.size * 3.8;
        ctx.drawImage(p.sprite, p.x - gr, p.y - gr, gr * 2, gr * 2);
        ctx.globalAlpha = 1;
      }

      for (let sIdx = cornerSparkles.length - 1; sIdx >= 0; sIdx -= 1) {
        const cs = cornerSparkles[sIdx];
        cs.x += cs.vx;
        cs.y += cs.vy;
        cs.life += 1;

        const csProg = cs.life / cs.maxLife;
        const csAlpha = Math.sin(csProg * Math.PI) * 0.9;

        if (cs.life >= cs.maxLife || csAlpha <= 0.01) {
          cornerSparkles.splice(sIdx, 1);
          continue;
        }

        if (cs.isStar) {
          drawFourPointSparkle(cs.x, cs.y, cs.size * 1.5, csAlpha, cs.color, 0);
        } else {
          ctx.fillStyle = `rgba(${cs.color.r},${cs.color.g},${cs.color.b},${csAlpha})`;
          ctx.beginPath();
          ctx.arc(cs.x, cs.y, cs.size * 0.55, 0, Math.PI * 2);
          ctx.fill();
        }
      }

      ctx.globalCompositeOperation = "source-over";
      if (!prefersReducedMotion) {
        animId = window.requestAnimationFrame(step);
      }
    };

    resize();
    window.addEventListener("resize", resize);
    step();

    return () => {
      window.removeEventListener("resize", resize);
      if (animId) window.cancelAnimationFrame(animId);
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 z-0 h-full w-full"
    />
  );
}
