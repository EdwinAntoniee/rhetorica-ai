import React from 'react';
import { AudioLines } from 'lucide-react';
import { cn } from '@/lib/utils';

const BUTTON_VARIANTS = {
  primary: 'bg-primary text-on-primary hover:bg-primary/90 active:scale-[0.98]',
  surface:
    'bg-surface text-on-surface border border-primary/25 hover:bg-surface/90 active:scale-[0.98]',
  subtle:
    'bg-background/25 text-primary border border-primary/25 hover:bg-background/40 active:scale-[0.98]',
  crimson:
    'bg-accent-crimson text-on-accent-crimson hover:opacity-90 active:scale-[0.98]',
  ghost: 'bg-transparent text-primary hover:bg-primary/10',
};

const BUTTON_SIZES = {
  sm: 'px-4 py-2 text-[12px] font-bold rounded-full gap-1.5',
  md: 'px-5 py-2.5 text-[14px] font-bold rounded-full gap-2',
  lg: 'px-7 py-3.5 text-[14px] font-bold rounded-full gap-2.5',
  icon: 'w-10 h-10 rounded-full justify-center',
};

export const Button = React.forwardRef(function Button(
  { className, variant = 'primary', size = 'md', type = 'button', disabled, ...props },
  ref
) {
  return (
    <button
      ref={ref}
      type={type}
      disabled={disabled}
      className={cn(
        'inline-flex items-center justify-center whitespace-nowrap font-label tracking-[0.25px] transition-all duration-150 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary disabled:pointer-events-none disabled:opacity-45 cursor-pointer',
        BUTTON_VARIANTS[variant] ?? BUTTON_VARIANTS.primary,
        BUTTON_SIZES[size] ?? BUTTON_SIZES.md,
        className
      )}
      {...props}
    />
  );
});

const BADGE_VARIANTS = {
  neutral: 'bg-surface/95 text-primary border-primary/25',
  navy: 'bg-primary text-on-primary border-primary',
  emerald: 'bg-accent-emerald text-on-accent-emerald border-accent-emerald',
  amber: 'bg-accent-amber text-on-accent-amber border-accent-amber',
  crimson: 'bg-accent-crimson text-on-accent-crimson border-accent-crimson',
  subtle: 'bg-background/25 text-primary border-primary/25',
};

export function Badge({ className, variant = 'neutral', ...props }) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full border px-3 py-1 font-label text-[12px] leading-[16px] font-bold tracking-[0.2px] tabular-nums',
        BADGE_VARIANTS[variant] ?? BADGE_VARIANTS.neutral,
        className
      )}
      {...props}
    />
  );
}

export function BrandMark({ compact = false, className }) {
  return (
    <span className={cn('inline-flex items-center gap-2.5', className)}>
      <span
        className={cn(
          'inline-flex items-center justify-center rounded-full bg-primary text-on-primary shrink-0',
          compact ? 'w-7 h-7' : 'w-8 h-8'
        )}
      >
        <AudioLines className={compact ? 'w-4 h-4' : 'w-[18px] h-[18px]'} aria-hidden="true" />
      </span>
      <span className="font-headline text-[14px] font-bold text-primary tracking-tight">
        Rhetorica AI
      </span>
    </span>
  );
}
