import React, { useState, useRef, useCallback } from 'react';

interface KaliLogo3DParallaxProps {
  variant?: 'compact' | 'hero';
  className?: string;
}

interface TiltState {
  rotateX: number;
  rotateY: number;
  glareX: number;
  glareY: number;
  active: boolean;
}

const INITIAL_TILT: TiltState = {
  rotateX: 0,
  rotateY: 0,
  glareX: 50,
  glareY: 35,
  active: false,
};

/**
 * Real 3D Parallax KaliGPT Logotype
 * Replicates the liquid-chrome Kali Linux dragon emblem across true Z-axis depth layers
 * inside a shared CSS 3D perspective scene (preserve-3d).
 */
export const KaliLogo3DParallax: React.FC<KaliLogo3DParallaxProps> = ({
  variant = 'compact',
  className = '',
}) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const [tilt, setTilt] = useState<TiltState>(INITIAL_TILT);

  const maxAngle = variant === 'hero' ? 16 : 20;

  const handleMouseMove = useCallback(
    (e: React.MouseEvent<HTMLDivElement>) => {
      const el = containerRef.current;
      if (!el) return;
      const rect = el.getBoundingClientRect();
      const px = (e.clientX - rect.left) / rect.width;
      const py = (e.clientY - rect.top) / rect.height;
      const rotateY = (px - 0.5) * maxAngle * 2;
      const rotateX = (0.5 - py) * maxAngle * 2;
      setTilt({
        rotateX,
        rotateY,
        glareX: Math.round(px * 100),
        glareY: Math.round(py * 100),
        active: true,
      });
    },
    [maxAngle]
  );

  const handleMouseLeave = useCallback(() => {
    setTilt(INITIAL_TILT);
  }, []);

  if (variant === 'compact') {
    return (
      <div
        ref={containerRef}
        onMouseMove={handleMouseMove}
        onMouseLeave={handleMouseLeave}
        className={`group relative flex items-center gap-3 select-none ${className}`}
        style={{ perspective: '650px' }}
      >
        {/* 3D Parallax Emblem Stage */}
        <div
          className="relative h-11 w-11 rounded-xl border border-white/20 bg-[#050608] shadow-[0_0_24px_rgba(210,225,240,0.18)] transition-transform duration-200 ease-out"
          style={{
            transformStyle: 'preserve-3d',
            transform: `rotateX(${tilt.rotateX}deg) rotateY(${tilt.rotateY}deg)`,
          }}
        >
          {/* Layer 1: Deep obsidian chrome aura */}
          <div
            className="pointer-events-none absolute inset-0 rounded-xl opacity-75"
            style={{
              transform: 'translateZ(-8px)',
              background: `radial-gradient(circle at ${tilt.glareX}% ${tilt.glareY}%, rgba(226,238,248,0.28), transparent 68%)`,
            }}
          />

          {/* Layer 2: Base Kali Linux liquid-chrome dragon */}
          <img
            src="/assets/kali-dragon-chrome.png"
            alt="KaliGPT Liquid Chrome Dragon Emblem"
            draggable={false}
            className="pointer-events-none absolute inset-0.5 h-10 w-10 rounded-lg object-contain mix-blend-screen"
            style={{ transform: 'translateZ(6px)' }}
          />

          {/* Layer 3: Elevated specular rim layer for real Z-depth separation */}
          <img
            src="/assets/kali-dragon-chrome.png"
            alt=""
            aria-hidden="true"
            draggable={false}
            className="pointer-events-none absolute inset-0.5 h-10 w-10 rounded-lg object-contain opacity-45 brightness-125 contrast-125 mix-blend-screen"
            style={{ transform: 'translateZ(14px) scale(1.03)' }}
          />

          {/* Layer 4: Specular glass glare */}
          <div
            className="pointer-events-none absolute inset-0 rounded-xl transition-opacity duration-200"
            style={{
              transform: 'translateZ(18px)',
              opacity: tilt.active ? 0.65 : 0.25,
              background: `radial-gradient(circle at ${tilt.glareX}% ${tilt.glareY}%, rgba(255,255,255,0.45), transparent 55%)`,
              mixBlendMode: 'overlay',
            }}
          />
        </div>

        {/* Liquid-Chrome Logotype Lockup */}
        <div>
          <h1 className="flex items-center text-lg font-extrabold tracking-tight leading-none">
            <span className="chrome-text-gradient">Kali</span>
            <span className="text-white/95">GPT</span>
            <span className="ml-2 rounded-md border border-white/20 bg-white/5 px-1.5 py-0.5 text-[10px] font-mono font-medium text-slate-300 shadow-inner">
              v2.0
            </span>
          </h1>
          <p className="text-[11px] font-mono tracking-wide text-slate-400 mt-1">
            LIQUID CHROME // SECURITY OPS CONSOLE
          </p>
        </div>
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      className={`relative mx-auto w-full max-w-3xl select-none ${className}`}
      style={{ perspective: '1100px' }}
    >
      {/* Shared 3D Parallax Hero Stage */}
      <div
        className="relative overflow-hidden rounded-2xl border border-white/15 bg-[#040507] p-6 sm:p-8 shadow-[0_24px_80px_rgba(0,0,0,0.85),0_0_40px_rgba(205,222,240,0.12)] transition-transform duration-200 ease-out"
        style={{
          transformStyle: 'preserve-3d',
          transform: `rotateX(${tilt.rotateX * 0.65}deg) rotateY(${tilt.rotateY * 0.65}deg)`,
        }}
      >
        {/* Depth Layer -1: 3D Liquid-Chrome Hero Visual Backdrop */}
        <div
          className="pointer-events-none absolute inset-0 opacity-45"
          style={{ transform: 'translateZ(-24px) scale(1.08)' }}
        >
          <img
            src="/assets/kaligpt-3d-hero.jpg"
            alt=""
            aria-hidden="true"
            draggable={false}
            className="h-full w-full object-cover object-center"
          />
          <div className="absolute inset-0 bg-gradient-to-t from-[#040507] via-[#040507]/60 to-[#040507]/30" />
        </div>

        {/* Depth Layer 0: Metallic Blueprint Grid */}
        <div
          className="pointer-events-none absolute inset-0 opacity-20"
          style={{
            transform: 'translateZ(-10px)',
            backgroundImage:
              'linear-gradient(rgba(220,232,245,0.14) 1px, transparent 1px), linear-gradient(90deg, rgba(220,232,245,0.14) 1px, transparent 1px)',
            backgroundSize: '32px 32px',
            maskImage: 'radial-gradient(ellipse at center, black 35%, transparent 80%)',
          }}
        />

        {/* Foreground Content Grid */}
        <div
          className="relative flex flex-col sm:flex-row items-center justify-between gap-6"
          style={{ transformStyle: 'preserve-3d' }}
        >
          {/* Left: Multi-Layer 3D Parallax Kali Dragon Emblem */}
          <div
            className="relative flex h-40 w-40 sm:h-48 sm:w-48 shrink-0 items-center justify-center"
            style={{ transformStyle: 'preserve-3d' }}
          >
            {/* Ambient Chrome Halo */}
            <div
              className="pointer-events-none absolute inset-3 rounded-full blur-2xl"
              style={{
                transform: 'translateZ(-16px)',
                background:
                  'radial-gradient(circle, rgba(215,232,248,0.28) 0%, rgba(120,165,205,0.1) 50%, transparent 75%)',
              }}
            />

            {/* Shadow Silhouette Depth Layer */}
            <img
              src="/assets/kali-dragon-chrome.png"
              alt=""
              aria-hidden="true"
              draggable={false}
              className="pointer-events-none absolute inset-0 h-full w-full object-contain opacity-30 blur-[3px] mix-blend-screen"
              style={{ transform: 'translateZ(8px) scale(0.98)' }}
            />

            {/* Primary Replicated Kali Linux Liquid-Chrome Dragon */}
            <img
              src="/assets/kali-dragon-chrome.png"
              alt="KaliGPT Real 3D Parallax Liquid-Chrome Dragon Logotype"
              draggable={false}
              className="pointer-events-none relative h-full w-full object-contain mix-blend-screen drop-shadow-[0_14px_24px_rgba(0,0,0,0.95)]"
              style={{ transform: 'translateZ(30px)' }}
            />

            {/* Specular Rim Highlight Layer (Z-separated for real parallax) */}
            <img
              src="/assets/kali-dragon-chrome.png"
              alt=""
              aria-hidden="true"
              draggable={false}
              className="pointer-events-none absolute inset-0 h-full w-full object-contain opacity-50 brightness-150 contrast-125 mix-blend-screen"
              style={{
                transform: `translateZ(46px) translate(${tilt.rotateY * 0.25}px, ${-tilt.rotateX * 0.25}px)`,
              }}
            />
          </div>

          {/* Right: 3D Floating Logotype Lockup */}
          <div
            className="flex-1 text-center sm:text-left space-y-3"
            style={{ transform: 'translateZ(26px)' }}
          >
            <div className="inline-flex items-center gap-2 rounded-full border border-white/20 bg-white/5 px-3 py-1 text-[11px] font-mono uppercase tracking-widest text-slate-200 backdrop-blur-sm">
              <span className="h-1.5 w-1.5 rounded-full bg-slate-200 shadow-[0_0_8px_#fff]" />
              <span>Real 3D Parallax // Liquid Chrome Edition</span>
            </div>

            <div className="text-3xl sm:text-5xl font-black tracking-tighter leading-none">
              <span className="chrome-text-gradient drop-shadow-[0_4px_20px_rgba(220,235,250,0.28)]">
                KALI
              </span>
              <span className="text-white">GPT</span>
            </div>

            <p className="text-xs sm:text-sm text-slate-300/90 max-w-md leading-relaxed">
              Authorized Security Operations &amp; Defensive Intelligence Console.
              Move cursor across the emblem to inspect live multi-plane Z-depth parallax.
            </p>
          </div>
        </div>

        {/* Dynamic Specular Chrome Glare Sweep */}
        <div
          className="pointer-events-none absolute inset-0 rounded-2xl transition-opacity duration-300"
          style={{
            transform: 'translateZ(52px)',
            opacity: tilt.active ? 0.5 : 0.16,
            background: `radial-gradient(circle at ${tilt.glareX}% ${tilt.glareY}%, rgba(255,255,255,0.26), transparent 52%)`,
            mixBlendMode: 'screen',
          }}
        />
      </div>
    </div>
  );
};
