import { cn } from "@/lib/cn";

interface PageHeroProps {
  eyebrow: string;
  title: string;
  editorialAccent?: string;
  description: string;
  className?: string;
  children?: React.ReactNode;
}

export function PageHero({
  eyebrow,
  title,
  editorialAccent,
  description,
  className,
  children,
}: PageHeroProps) {
  return (
    <section
      className={cn(
        "bg-editorial-grid relative border-b border-line py-16 sm:py-20 lg:py-24",
        className,
      )}
    >
      <div className="container-sg">
        <div className="max-w-3xl space-y-5">
          <p className="font-mono text-xs font-medium tracking-[0.16em] text-accent uppercase">
            {eyebrow}
          </p>
          <h1 className="text-4xl leading-[1.1] font-semibold tracking-tight text-ink sm:text-5xl">
            {title}
            {editorialAccent ? (
              <>
                {" "}
                <span className="font-display font-normal italic">{editorialAccent}</span>
              </>
            ) : null}
          </h1>
          <p className="max-w-2xl text-base leading-relaxed text-ink-secondary sm:text-lg">
            {description}
          </p>
          {children ? <div className="pt-2">{children}</div> : null}
        </div>
      </div>
    </section>
  );
}
